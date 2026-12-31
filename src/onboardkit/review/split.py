"""Say that one record does not belong with the others it is grouped with (E27-S4)."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from sqlalchemy import Engine

from onboardkit.ingest.files import SubmissionError
from onboardkit.ingest.submit import firm_and_submission, latest_matched
from onboardkit.matching.decide import APPROVED, REJECTED, keep, lock
from onboardkit.matching.mentions import mentions, reference
from onboardkit.matching.rules import Key, key
from onboardkit.matching.store import listed
from onboardkit.standardize.apply import decisions_for
from onboardkit.standardize.build import grouped


@dataclass(frozen=True)
class Split:
    apart_from: tuple[str, ...]  # rejected against the record
    joined: tuple[tuple[str, str], ...]  # approved, so that the others stay together


def _without(pairs: Iterable[tuple[Key, Key]], member: Key) -> list[tuple[Key, Key]]:
    return [pair for pair in pairs if member not in pair]


def split(
    engine: Engine,
    firm: str,
    name: str,
    submission_id: int | None = None,
    who: str | None = None,
    why: str | None = None,
) -> Split:
    """Reject ``name`` against every mention it is joined to, in one transaction."""
    with engine.connect() as connection:
        if submission_id is None:
            submission_id = latest_matched(connection, firm)
    pairs = listed(engine, firm, submission_id, kind="person").pairs
    with engine.begin() as connection:
        firm_id = firm_and_submission(connection, firm, submission_id)
        lock(connection, firm_id)
        people = {
            key(m): m for m in mentions(connection, firm, submission_id) if m.kind == "person"
        }
        found = next((k for k, m in people.items() if reference(m) == name), None)
        if found is None:
            raise SubmissionError(f"submission {submission_id} has no person mention {name!r}")
        said = decisions_for(connection, firm_id, submission_id)
        rejected = {frozenset(pair) for pair in said.rejected}
        held = [*said.approved, *said.automatic]
        ruled = [
            (p.left.key, p.right.key)
            for p in pairs
            if p.verdict == "match" and p.same_group and not p.decision
        ]
        linked = grouped([*held, *ruled], set()) if held or ruled else {}
        others = sorted(set(linked.get(found, ())) - {found})
        if not others:
            raise SubmissionError(f"{name} is not joined to any other record")

        # What the model holds together now, and what of it would hold without this record.
        together = sorted(set(grouped(held, rejected).get(found, ())) - {found})
        after = grouped(_without(held, found), rejected)
        pieces: dict[int, Key] = {}
        for member in together:
            pieces.setdefault(id(after[member]) if member in after else id(member), member)
        kept = list(pieces.values())

        def record(other: Key, mine: Key, decision: str, reason: str | None) -> None:
            pair = (mine, other)
            named = {k: people[k] for k in pair}
            keep(connection, firm_id, submission_id, "person", pair, decision, named, who, reason)

        for other in others:
            record(other, found, REJECTED, why)
        joined = []
        for member in kept[1:]:
            record(member, kept[0], APPROVED, f"kept together when {name} was split off")
            joined.append((reference(people[kept[0]]), reference(people[member])))
    return Split(tuple(reference(people[k]) for k in others), tuple(joined))
