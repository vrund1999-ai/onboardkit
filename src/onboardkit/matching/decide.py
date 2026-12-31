"""What a person says about two mentions (E22-S1).

A decision is kept beside the candidates and changes no verdict, group or model entity.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace

from sqlalchemy import Connection, Engine, func, select
from sqlalchemy.dialects.postgresql import insert

from onboardkit.ingest.files import SubmissionError
from onboardkit.ingest.submit import find_firm, firm_and_submission, latest_matched
from onboardkit.matching.mentions import Mention, mentions
from onboardkit.matching.rules import Key, key
from onboardkit.matching.store import Listed, applied_of, decisions_of, listed, pair_key
from onboardkit.model import log
from onboardkit.model import tables as t

APPROVED, REJECTED = "approved", "rejected"


@dataclass(frozen=True)
class Decided:
    kind: str
    left: str  # "file:row:slot"
    right: str
    decision: str


def reference(mention: Mention) -> str:
    """How a person names a mention: ``file:row:slot``, with ``[sheet]`` after the file."""
    sheet = f"[{mention.sheet}]" if mention.sheet else ""
    return f"{mention.file}{sheet}:{mention.row_number}:{mention.slot}"


def waiting(
    engine: Engine, firm: str, submission_id: int | None = None, kind: str | None = None
) -> Listed:
    """The matches and uncertain pairs of a submission that nobody has decided on."""
    found = listed(engine, firm, submission_id, kind=kind)
    pairs = tuple(
        p for p in found.pairs if p.verdict != "different" and not (p.decision or p.by_threshold)
    )
    return replace(found, pairs=pairs)


def _lock(connection: Connection, firm_id: int) -> None:
    # One change of a firm at a time, as when its model is rebuilt (E14-S1).
    connection.execute(
        select(t.firm.c.id).where(t.firm.c.id == firm_id).with_for_update(key_share=True)
    )


def _keep(
    connection: Connection,
    firm_id: int,
    submission_id: int,
    kind: str,
    pair: tuple[Key, Key],
    decision: str,
    named: dict[Key, Mention],
    who: str | None,
    why: str | None,
) -> None:
    left, right = pair_key(*pair)
    c = t.match_decision.c
    previous = connection.execute(
        select(c.decision).where(
            c.firm_id == firm_id,
            c.left_record_id == left[0],
            c.left_slot == left[1],
            c.right_record_id == right[0],
            c.right_slot == right[1],
        )
    ).scalar_one_or_none()
    subject = " = ".join(sorted(reference(named[side]) for side in (left, right)))
    log.record(
        connection,
        firm_id,
        f"match {decision}",
        [(f"{kind} {subject}", submission_id, previous)],
        who,
        why,
    )
    statement = insert(t.match_decision).values(
        firm_id=firm_id,
        submission_id=submission_id,
        kind=kind,
        left_record_id=left[0],
        left_slot=left[1],
        right_record_id=right[0],
        right_slot=right[1],
        decision=decision,
    )
    connection.execute(
        statement.on_conflict_do_update(
            constraint="uq_match_decision_pair",
            set_={"decision": decision, "decided_at": func.now()},
        )
    )


def decide(
    engine: Engine,
    firm: str,
    numbers: Sequence[int],
    decision: str,
    who: str | None = None,
    why: str | None = None,
) -> int:
    """Decide on candidates by number: all of them, or none when one is not the firm's."""
    c = t.match_candidate.c
    with engine.begin() as connection:
        firm_id = find_firm(connection, firm)
        _lock(connection, firm_id)
        query = select(t.match_candidate).where(c.firm_id == firm_id, c.id.in_(numbers))
        found = {row.id: row for row in connection.execute(query)}
        if missing := sorted(set(numbers) - found.keys()):
            raise SubmissionError(
                f"firm {firm!r} has no candidate {', '.join(map(str, missing))}; "
                "`onboardkit matches` shows their numbers"
            )
        named = {
            number: {key(m): m for m in mentions(connection, firm, number)}
            for number in {row.submission_id for row in found.values()}
        }
        for _, row in sorted(found.items()):
            pair = ((row.left_record_id, row.left_slot), (row.right_record_id, row.right_slot))
            _keep(
                connection,
                firm_id,
                row.submission_id,
                row.kind,
                pair,
                decision,
                named[row.submission_id],
                who,
                why,
            )
    return len(found)


def decide_by_hand(
    engine: Engine,
    firm: str,
    left: str,
    right: str,
    decision: str,
    submission_id: int | None = None,
    who: str | None = None,
    why: str | None = None,
) -> None:
    """Decide on any two mentions of one kind, whether or not matching paired them."""
    with engine.begin() as connection:
        if submission_id is None:
            submission_id = latest_matched(connection, firm)
        firm_id = firm_and_submission(connection, firm, submission_id)
        _lock(connection, firm_id)
        by_name = {reference(m): m for m in mentions(connection, firm, submission_id)}
        for name in (left, right):
            if name not in by_name:
                raise SubmissionError(
                    f"submission {submission_id} has no mention {name!r}; name one as "
                    "file:row:slot, for example crm/crm_contacts.csv:2:contact"
                )
        first, second = by_name[left], by_name[right]
        if key(first) == key(second):
            raise SubmissionError("a decision needs two different mentions")
        if first.kind != second.kind:
            raise SubmissionError(f"a {first.kind} cannot be matched with a {second.kind}")
        _keep(
            connection,
            firm_id,
            submission_id,
            first.kind,
            (key(first), key(second)),
            decision,
            {key(first): first, key(second): second},
            who,
            why,
        )


def decisions(engine: Engine, firm: str, submission_id: int | None = None) -> list[Decided]:
    """What was decided for a submission, and what a threshold applied, by the mentions' names."""
    with engine.connect() as connection:
        if submission_id is None:
            submission_id = latest_matched(connection, firm)
        firm_id = firm_and_submission(connection, firm, submission_id)
        named = {key(m): m for m in mentions(connection, firm, submission_id)}
        found = {
            pair: f"by threshold {confidence:.2f}"
            for pair, confidence in applied_of(connection, firm_id, submission_id).items()
        } | decisions_of(connection, firm_id, submission_id)
    return sorted(
        (
            Decided(named[a].kind, reference(named[a]), reference(named[b]), decision)
            for (a, b), decision in found.items()
        ),
        key=lambda d: (d.decision, d.kind, d.left, d.right),
    )
