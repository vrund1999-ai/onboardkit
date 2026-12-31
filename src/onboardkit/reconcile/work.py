"""The exceptions as a list to work through: what matters first, and what was done (E33).

An exception is named by its account, what is wrong and the source, so what was recorded about it
is found again after the model is rebuilt. Accepting holds while the two values stay the same.
Marking fixed holds for the submission it was marked in: a later one that still shows it reopens
it. Entries are only ever added.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from sqlalchemy import Engine, insert, select

from onboardkit.ingest.files import SubmissionError
from onboardkit.ingest.submit import find_firm
from onboardkit.model import tables as t
from onboardkit.reconcile.find import MISSING, STALE, Finding, find, latest_built

ASSIGNED, NOTED, ACCEPTED, FIXED, REOPENED = "assigned", "noted", "accepted", "fixed", "reopened"
CLOSING = (ACCEPTED, FIXED, REOPENED)

HIGH, MEDIUM, LOW = "high", "medium", "low"
RANK = {HIGH: 0, MEDIUM: 1, LOW: 2}
LARGE_GAP = Decimal("10000")
LARGE_SHARE = Decimal("0.02")


@dataclass(frozen=True)
class Entry:
    submission_id: int
    made_at: datetime
    reviewer: str
    action: str
    detail: str | None
    believed_value: str
    value: str


@dataclass(frozen=True)
class Item:
    finding: Finding
    severity: str
    status: str  # "open", or the entry that closed it
    assignee: str | None
    note: str | None
    reopened: bool  # it was closed, and no longer is because the data says otherwise

    @property
    def key(self) -> str:
        return key_of(self.finding)


def key_of(finding: Finding) -> str:
    field = finding.field or {MISSING: "missing", STALE: "stale"}[finding.kind]
    return f"{finding.account_number}:{field}:{finding.source}"


def _gap(finding: Finding) -> Decimal:
    if finding.field != "balance":
        return Decimal(0)
    return abs(Decimal(finding.believed_value) - Decimal(finding.value))


def severity(finding: Finding) -> str:
    """How much an exception matters.

    An account the custodian lacks is high, one the CRM lacks medium, one the book lacks low, as
    is one only the book still lists. A different type, status, registration or ownership is
    medium, as is a person or household the CRM lacks; a household the book lacks is low. A
    balance is high when it is $10,000 or 2 percent out, low when within tolerance, and medium
    otherwise.
    """
    if finding.kind == STALE:
        return LOW
    if finding.field in ("person", "household"):
        return LOW if finding.source == "book_of_business" else MEDIUM
    if finding.kind == MISSING:
        return {"custodian": HIGH, "crm": MEDIUM}.get(finding.source, LOW)
    if finding.field != "balance":
        return MEDIUM
    if not finding.material:
        return LOW
    gap, base = _gap(finding), abs(Decimal(finding.believed_value))
    return HIGH if gap >= LARGE_GAP or gap >= base * LARGE_SHARE else MEDIUM


def judged(finding: Finding, entries: Sequence[Entry], submission_id: int) -> Item:
    """One exception with what its entries, oldest first, say about it now."""
    latest = {entry.action: entry for entry in entries}
    closing = next((e for e in reversed(entries) if e.action in CLOSING), None)
    holds = False
    if closing and closing.action == ACCEPTED:
        holds = (closing.believed_value, closing.value) == (finding.believed_value, finding.value)
    elif closing and closing.action == FIXED:
        holds = closing.submission_id == submission_id
    assigned, noted = latest.get(ASSIGNED), latest.get(NOTED)
    return Item(
        finding,
        severity(finding),
        closing.action if closing and holds else "open",
        assigned.detail if assigned else None,
        noted.detail if noted else None,
        closing is not None and closing.action != REOPENED and not holds,
    )


def _entries(engine: Engine, firm: str) -> tuple[int, int, dict[str, list[Entry]]]:
    """(the firm, the submission its model is from, each exception's entries oldest first)."""
    c = t.exception_log.c
    with engine.connect() as connection:
        firm_id = find_firm(connection, firm)
        submission_id = latest_built(connection, firm_id, firm)
        found: dict[str, list[Entry]] = {}
        query = select(t.exception_log).where(c.firm_id == firm_id).order_by(c.id)
        for row in connection.execute(query):
            found.setdefault(f"{row.account_number}:{row.field}:{row.source}", []).append(
                Entry(
                    row.submission_id,
                    row.made_at,
                    row.reviewer,
                    row.action,
                    row.detail,
                    row.believed_value,
                    row.value,
                )
            )
    return firm_id, submission_id, found


def worklist(engine: Engine, firm: str) -> list[Item]:
    """Every exception, the most severe first, the larger gap first among equals."""
    _, submission_id, entries = _entries(engine, firm)
    items = [
        judged(finding, entries.get(key_of(finding), []), submission_id)
        for finding in find(engine, firm)
    ]
    return sorted(items, key=lambda i: (RANK[i.severity], -_gap(i.finding), i.key))


def history(engine: Engine, firm: str, key: str) -> list[Entry]:
    return _entries(engine, firm)[2].get(key, [])


def record(
    engine: Engine, firm: str, key: str, action: str, who: str, detail: str | None = None
) -> None:
    """Add one entry about an exception that is in the list now."""
    who, detail = who.strip(), (detail or "").strip() or None
    if not who:
        raise SubmissionError("say who is doing this")
    if action in (ASSIGNED, NOTED, ACCEPTED) and detail is None:
        needed = {ASSIGNED: "who it is assigned to", NOTED: "the explanation", ACCEPTED: "why"}
        raise SubmissionError(f"say {needed[action]}")
    firm_id, submission_id, _ = _entries(engine, firm)
    finding = next((f for f in find(engine, firm) if key_of(f) == key), None)
    if finding is None:
        raise SubmissionError(f"there is no exception {key!r}; `reconcile show` lists them")
    account_number, field, source = key.rsplit(":", 2)
    with engine.begin() as connection:
        connection.execute(
            insert(t.exception_log).values(
                firm_id=firm_id,
                submission_id=submission_id,
                reviewer=who,
                action=action,
                account_number=account_number,
                field=field,
                source=source,
                detail=detail,
                believed_value=finding.believed_value,
                value=finding.value,
            )
        )
