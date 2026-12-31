"""Decide together the person pairs that are alike for the same reason (E27-S3)."""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass

from sqlalchemy import Engine

from onboardkit.ingest.files import SubmissionError
from onboardkit.matching.decide import APPROVED, decide
from onboardkit.matching.mentions import mentions
from onboardkit.matching.rules import Context, Key, compare_people, key, names_together, table
from onboardkit.matching.store import Listed, Pair, listed


@dataclass(frozen=True)
class Pattern:
    rule: str
    verdict: str
    confidence: float
    pairs: int


@dataclass(frozen=True)
class Selection:
    chosen: tuple[Pair, ...]
    held: tuple[Pair, ...]  # waiting, but another record conflicts: decide these one at a time


def _waits(pair: Pair) -> bool:
    return pair.verdict != "different" and not (pair.decision or pair.by_threshold)


def choose(
    pairs: Iterable[Pair],
    joined: Iterable[tuple[Key, Key]],
    conflicts: Callable[[Key, Key], bool],
    joining: bool,
) -> Selection:
    """Leave out every pair whose two sides, with all they are joined to, hold a conflict.

    When ``joining`` (an approval), each chosen pair joins its sides before the next is looked
    at, so that a chain of approvals cannot bring two conflicting records together.
    """
    group: dict[Key, set[Key]] = {}

    def of(member: Key) -> set[Key]:
        return group.setdefault(member, {member})

    def join(a: Key, b: Key) -> None:
        merged = of(a) | of(b)
        for member in merged:
            group[member] = merged

    for a, b in joined:
        join(a, b)
    chosen, held = [], []
    for pair in sorted(pairs, key=lambda p: (-p.confidence, p.left.key, p.right.key)):
        a, b = pair.left.key, pair.right.key
        if any(conflicts(x, y) for x in of(a) for y in of(b) if x != y):
            held.append(pair)
            continue
        chosen.append(pair)
        if joining:
            join(a, b)
    return Selection(tuple(chosen), tuple(held))


def _people(engine: Engine, firm: str, submission_id: int | None) -> Listed:
    return listed(engine, firm, submission_id, kind="person")


def patterns(engine: Engine, firm: str, submission_id: int | None = None) -> list[Pattern]:
    """The rules that left person pairs waiting, the one holding most first."""
    waiting = [p for p in _people(engine, firm, submission_id).pairs if _waits(p)]
    counts = Counter((p.rule, p.verdict, p.confidence) for p in waiting)
    return [Pattern(*what, count) for what, count in sorted(counts.items(), key=lambda c: -c[1])]


def select(
    engine: Engine, firm: str, rule: str, decision: str, submission_id: int | None = None
) -> Selection:
    """What deciding ``rule`` in bulk would decide, and what it would leave."""
    if rule not in table()["person"]:
        raise SubmissionError(f"there is no person rule {rule!r}; see `onboardkit review patterns`")
    found = _people(engine, firm, submission_id)
    with engine.connect() as connection:
        people = {
            key(m): m for m in mentions(connection, firm, found.submission_id) if m.kind == "person"
        }
    context = Context(names_together(people.values()), {})
    joined = [
        (p.left.key, p.right.key)
        for p in found.pairs
        if p.decision == APPROVED
        or p.by_threshold
        or (p.verdict == "match" and p.same_group and not p.decision)
    ]
    return choose(
        [p for p in found.pairs if p.rule == rule and _waits(p)],
        joined,
        lambda a, b: compare_people(people[a], people[b], context).conflicting,
        joining=decision == APPROVED,
    )


def decide_all(
    engine: Engine,
    firm: str,
    selection: Selection,
    decision: str,
    who: str | None = None,
    why: str | None = None,
) -> int:
    if not selection.chosen:
        return 0
    return decide(engine, firm, [p.number for p in selection.chosen], decision, who, why)
