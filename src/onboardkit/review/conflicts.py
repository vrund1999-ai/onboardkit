"""Where reviewers disagreed, read from the record of decisions (E28-S1)."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from sqlalchemy import Engine, select

from onboardkit.ingest.files import SubmissionError
from onboardkit.ingest.submit import find_firm
from onboardkit.model import log
from onboardkit.model import tables as t

CONFIRMED = "disagreement confirmed"
# What an entry says about its item. What a threshold did is not a reviewer's view.
STANCES = {
    f"{kind} {said}": said
    for kind, said in (
        ("match", "approved"),
        ("match", "rejected"),
        ("mapping", "approved"),
        ("mapping", "rejected"),
        ("mapping", "withdrawn"),
    )
} | {"match decision withdrawn": "withdrawn"}


@dataclass(frozen=True)
class Conflict:
    earlier: log.Entry  # what the other reviewer had decided
    latest: log.Entry  # what stands now; its number is the conflict's


def _item(entry: log.Entry) -> tuple[int | None, str]:
    subject = entry.subject
    if subject.startswith("mapping of "):
        subject = subject.rsplit(" as ", 1)[0]  # the file, whatever layout was proposed
    return entry.submission, subject


def open_conflicts(entries: Iterable[log.Entry]) -> list[Conflict]:
    """The flags nobody has cleared, from the entries oldest first."""
    standing: dict[tuple[int | None, str], log.Entry] = {}
    flagged: dict[tuple[int | None, str], Conflict] = {}
    for entry in entries:
        item = _item(entry)
        if entry.action == CONFIRMED:
            flagged.pop(item, None)
            continue
        stance = STANCES.get(entry.action)
        if stance is None:
            continue
        before = standing.get(item)
        standing[item] = entry
        if before and STANCES[before.action] != stance and before.who != entry.who:
            flagged[item] = Conflict(before, entry)
        elif item in flagged:
            flagged[item] = Conflict(flagged[item].earlier, entry)
    return sorted(flagged.values(), key=lambda c: c.latest.number)


def conflicts(engine: Engine, firm: str) -> list[Conflict]:
    return open_conflicts(log.history(engine, firm))


def confirm(
    engine: Engine, firm: str, number: int, who: str | None = None, why: str | None = None
) -> Conflict:
    """Clear one flag, leaving the latest decision as it is."""
    with engine.begin() as connection:
        firm_id = find_firm(connection, firm)
        # One change of a firm at a time, as for a decision.
        connection.execute(
            select(t.firm.c.id).where(t.firm.c.id == firm_id).with_for_update(key_share=True)
        )
        found = next((c for c in conflicts(engine, firm) if c.latest.number == number), None)
        if found is None:
            raise SubmissionError(
                f"firm {firm!r} has no disagreement {number}; see `onboardkit review conflicts`"
            )
        log.record(
            connection,
            firm_id,
            CONFIRMED,
            [(found.latest.subject, found.latest.submission, STANCES.get(found.latest.action))],
            who,
            why,
        )
    return found
