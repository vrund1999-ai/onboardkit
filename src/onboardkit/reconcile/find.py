"""Exceptions: accounts a source lacks, and facts two sources state differently (E32).

Nothing is stored. The list is worked out from the model and the cells each value came from, so
building the model again changes the list with it.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import Connection, Engine, select

from onboardkit.ingest.files import SubmissionError
from onboardkit.ingest.submit import find_firm
from onboardkit.model import tables as t
from onboardkit.reconcile.rules import DEFAULT, order_of

COMPARED = ("balance", "type")
ABSOLUTE = Decimal("1.00")
SHARE = Decimal("0.001")

# A book of business often writes only "IRA". That says less than the kind of IRA, not otherwise.
BROADER = {"ira": frozenset({"traditional_ira", "rollover_ira"})}
CLOSED = "closed"

MISSING = "missing"
DIFFERS = "differs"


@dataclass(frozen=True)
class Stated:
    """What one source says about one fact, and where it says it."""

    value: str
    written: str  # the text of the cell
    where: str  # file, sheet and row


@dataclass(frozen=True)
class Finding:
    kind: str  # MISSING or DIFFERS
    account_number: str
    field: str  # empty for a missing account
    source: str  # the source that lacks the account, or disagrees
    believed: str  # the source whose word is taken
    believed_value: str = ""
    value: str = ""
    material: bool = True
    where: str = ""  # the disagreeing cell; for a missing account, where the believed source has it


def is_material(field: str, believed: str, other: str) -> bool:
    """A balance within $1 or 0.1 percent of the believed one is rounding, not a disagreement."""
    if field != "balance":
        return True
    base, value = Decimal(believed), Decimal(other)
    return abs(base - value) > max(ABSOLUTE, abs(base) * SHARE)


def agrees(field: str, believed: str, other: str) -> bool:
    if field != "type":
        return believed == other
    return (
        believed == other
        or believed in BROADER.get(other, ())
        or other in BROADER.get(believed, ())
    )


def compare(
    account_number: str,
    delivered: frozenset[str],
    present: Mapping[str, str],
    stated: Mapping[str, Mapping[str, Stated]],
    closed: bool = False,
    order: Sequence[str] = DEFAULT,
) -> list[Finding]:
    """The exceptions of one account.

    ``delivered`` is the kinds of source the firm sent, ``present`` where each of them has the
    account, and ``stated`` what each says, by field and then by source. ``order`` is whom to
    believe, first to last. A ``closed`` account is not
    missed in the book of business: it keeps those on an archive sheet, which is not read.
    """
    holders = [source for source in order if source in present]
    if not holders:
        return []
    found = [
        Finding(MISSING, account_number, "", source, holders[0], where=present[holders[0]])
        for source in order
        if source in delivered
        and source not in present
        and not (closed and source == "book_of_business")
    ]
    for field in COMPARED:
        said = stated.get(field, {})
        sources = [source for source in order if source in said]
        if len(sources) < 2:
            continue
        believed = said[sources[0]]
        for source in sources[1:]:
            other = said[source]
            if agrees(field, believed.value, other.value):
                continue
            found.append(
                Finding(
                    DIFFERS,
                    account_number,
                    field,
                    source,
                    sources[0],
                    believed.value,
                    other.value,
                    is_material(field, believed.value, other.value),
                    other.where,
                )
            )
    return found


def latest_built(connection: Connection, firm_id: int, firm: str) -> int:
    s = t.submission.c
    built = connection.execute(
        select(s.id).where(s.firm_id == firm_id, s.in_model).order_by(s.id.desc()).limit(1)
    ).scalar_one_or_none()
    if built is None:
        raise SubmissionError(f"firm {firm!r} has no model yet; standardize a submission first")
    return int(built)


def delivered_sources(connection: Connection, firm_id: int, submission_id: int) -> frozenset[str]:
    f, s = t.submission_file.c, t.source_system.c
    query = (
        select(s.kind)
        .join(t.submission_file, f.source_system_id == s.id)
        .where(f.firm_id == firm_id, f.submission_id == submission_id, f.layout.is_not(None))
    )
    return frozenset(connection.execute(query).scalars())


def find(engine: Engine, firm: str) -> list[Finding]:
    """Every exception in the firm's model, by account, then field, then source."""
    with engine.connect() as connection:
        firm_id = find_firm(connection, firm)
        submission_id = latest_built(connection, firm_id, firm)
        return find_in(connection, firm_id, submission_id)


def find_in(connection: Connection, firm_id: int, submission_id: int) -> list[Finding]:
    """The same, in the caller's work, for the model built from this submission."""
    o, r, a, b = t.value_origin.c, t.source_record.c, t.account.c, t.balance.c
    s = t.source_system.c
    delivered = delivered_sources(connection, firm_id, submission_id)
    order = order_of(connection, firm_id)
    accounts = connection.execute(
        select(a.id, a.account_number, a.status).where(a.firm_id == firm_id)
    ).all()
    present: dict[int, dict[str, str]] = {}
    stated: dict[int, dict[str, dict[str, Stated]]] = {}
    balances = {
        row.id: (row.account_id, row.amount)
        for row in connection.execute(
            select(b.id, b.account_id, b.amount).where(b.firm_id == firm_id)
        )
    }
    origins = (
        select(
            o.account_id,
            o.balance_id,
            o.fact,
            o.column_name,
            o.original_value,
            r.standardized,
            r.file,
            r.sheet,
            r.row_number,
            s.kind,
        )
        .join(t.source_record, r.id == o.source_record_id)
        .join(t.source_system, s.id == r.source_system_id)
        .where(o.firm_id == firm_id, o.fact.in_(("account_number", "type", "amount")))
        .order_by(o.id)
    )
    for row in connection.execute(origins):
        sheet = f" [{row.sheet}]" if row.sheet else ""
        where = f"{row.file}{sheet} row {row.row_number}"
        if row.fact == "amount":
            account_id, amount = balances[row.balance_id]
            field, value = "balance", f"{amount:.2f}"
        elif row.account_id is None:
            continue
        else:
            account_id = row.account_id
            if row.fact == "account_number":
                present.setdefault(account_id, {}).setdefault(row.kind, where)
                continue
            field, value = "type", str(row.standardized[row.column_name]["value"])
        said = stated.setdefault(account_id, {}).setdefault(field, {})
        said.setdefault(row.kind, Stated(value, row.original_value, where))
    found = [
        finding
        for account_id, number, status in accounts
        for finding in compare(
            number,
            delivered,
            present.get(account_id, {}),
            stated.get(account_id, {}),
            status == CLOSED,
            order,
        )
    ]
    return sorted(found, key=lambda f: (f.account_number, f.kind, f.field, f.source))
