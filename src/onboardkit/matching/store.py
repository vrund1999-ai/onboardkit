"""Store a submission's matching candidates, and read them back (E20-S3).

Stored are the pairs a person or a later step could want: matches, uncertain pairs, and pairs
kept apart by strong evidence. A pair with nothing in its favor is not a candidate.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field

from sqlalchemy import Connection, Engine, delete, func, insert, select

from onboardkit.ingest.files import SubmissionError
from onboardkit.ingest.submit import firm_and_submission, latest_matched
from onboardkit.lineage.rows import place
from onboardkit.matching.groups import Matches, match
from onboardkit.matching.mentions import Mention, mentions
from onboardkit.matching.rules import Candidate, Evidence, Key, key
from onboardkit.model import tables as t

STRONG_CONFLICT = "strong_conflict"


@dataclass(frozen=True)
class Stored:
    submission_id: int
    mentions: int
    verdicts: Counter[tuple[str, str]]  # (kind, verdict) of the stored candidates
    groups: dict[str, int]


def _kept(candidate: Candidate) -> bool:
    return candidate.verdict != "different" or candidate.rule == STRONG_CONFLICT


def _group_of(matches: Matches) -> dict[tuple[str, Key], int]:
    return {
        (kind, member): number
        for kind, groups in (("person", matches.people), ("household", matches.households))
        for number, members in enumerate(groups)
        for member in members
    }


def _require_standardized(connection: Connection, firm_id: int, submission_id: int) -> None:
    r, f = t.source_record.c, t.submission_file.c
    query = (
        select(func.count())
        .select_from(t.source_record)
        .join(t.submission_file, f.id == r.submission_file_id)
        .where(r.firm_id == firm_id, f.submission_id == submission_id, r.standardized.is_not(None))
    )
    if not connection.execute(query).scalar_one():
        raise SubmissionError(
            f"submission {submission_id} is not standardized; run `onboardkit standardize` first"
        )


def _remove(connection: Connection, firm_id: int, submission_id: int) -> None:
    c, e = t.match_candidate.c, t.match_evidence.c
    of_submission = (c.firm_id == firm_id, c.submission_id == submission_id)
    connection.execute(
        delete(t.match_evidence).where(
            e.firm_id == firm_id, e.candidate_id.in_(select(c.id).where(*of_submission))
        )
    )
    said = t.match_suggestion.c
    connection.execute(
        delete(t.match_suggestion).where(
            said.firm_id == firm_id, said.candidate_id.in_(select(c.id).where(*of_submission))
        )
    )
    connection.execute(delete(t.match_candidate).where(*of_submission))


def forget_records(connection: Connection, firm_id: int, records: Sequence[int]) -> None:
    """Drop the candidates that name any of these rows: what they said no longer stands."""
    c, e, said = t.match_candidate.c, t.match_evidence.c, t.match_suggestion.c
    touched = select(c.id).where(
        c.firm_id == firm_id, c.left_record_id.in_(records) | c.right_record_id.in_(records)
    )
    connection.execute(
        delete(t.match_evidence).where(e.firm_id == firm_id, e.candidate_id.in_(touched))
    )
    connection.execute(
        delete(t.match_suggestion).where(said.firm_id == firm_id, said.candidate_id.in_(touched))
    )
    connection.execute(delete(t.match_candidate).where(c.id.in_(touched)))


def run_match(engine: Engine, firm: str, submission_id: int) -> Stored:
    """Match a standardized submission and replace its candidates, in one transaction."""
    with engine.begin() as connection:
        firm_id = firm_and_submission(connection, firm, submission_id)
        # One change of a firm at a time, as when its model is rebuilt (E14-S1).
        connection.execute(
            select(t.firm.c.id).where(t.firm.c.id == firm_id).with_for_update(key_share=True)
        )
        _require_standardized(connection, firm_id, submission_id)
        found = mentions(connection, firm, submission_id)
        matches = match(found)
        group_of = _group_of(matches)
        kept = [c for c in matches.candidates if _kept(c)]
        _remove(connection, firm_id, submission_id)
        if kept:
            rows = [
                {
                    "firm_id": firm_id,
                    "submission_id": submission_id,
                    "kind": c.kind,
                    "left_record_id": c.left[0],
                    "left_slot": c.left[1],
                    "right_record_id": c.right[0],
                    "right_slot": c.right[1],
                    "rule": c.rule,
                    "verdict": c.verdict,
                    "confidence": c.confidence,
                    "same_group": group_of[c.kind, c.left] == group_of[c.kind, c.right],
                }
                for c in kept
            ]
            ids = connection.execute(
                insert(t.match_candidate).returning(
                    t.match_candidate.c.id, sort_by_parameter_order=True
                ),
                rows,
            ).scalars()
            connection.execute(
                insert(t.match_evidence),
                [
                    {
                        "firm_id": firm_id,
                        "candidate_id": candidate_id,
                        "fact": e.fact,
                        "finding": e.finding,
                        "supports": e.supports,
                        "strong": e.strong,
                    }
                    for candidate_id, c in zip(ids.all(), kept, strict=True)
                    for e in c.evidence
                ],
            )
    return Stored(
        submission_id,
        len(found),
        Counter((c.kind, c.verdict) for c in kept),
        {"person": len(matches.people), "household": len(matches.households)},
    )


@dataclass(frozen=True)
class Side:
    key: Key
    where: str
    slot: str
    name: str


@dataclass(frozen=True)
class Pair:
    kind: str
    left: Side
    right: Side
    rule: str
    verdict: str
    confidence: float
    same_group: bool
    evidence: tuple[Evidence, ...]
    note: str = ""  # what the AI service said about it
    number: int = field(default=0, compare=False)  # the candidate's; a re-match changes it
    decision: str = ""  # what a person said: approved, rejected or nothing yet
    by_threshold: bool = False  # the model holds it because it was sure enough


@dataclass(frozen=True)
class Listed:
    firm: str
    submission_id: int
    pairs: tuple[Pair, ...]  # matches first, then by confidence


def _side(mention: Mention) -> Side:
    wanted = ("name",) if mention.kind == "household" else ("first_name", "last_name", "suffix")
    name = " ".join(mention.facts[f].value for f in wanted if f in mention.facts)
    where = place(mention.file, mention.sheet, mention.row_number)
    return Side(key(mention), where, mention.slot, name or "(no name)")


def pair_key(left: Key, right: Key) -> tuple[Key, Key]:
    """Two mentions in the one order a decision is kept in."""
    return (left, right) if left <= right else (right, left)


def decisions_of(
    connection: Connection, firm_id: int, submission_id: int
) -> dict[tuple[Key, Key], str]:
    d = t.match_decision.c
    query = select(t.match_decision).where(d.firm_id == firm_id, d.submission_id == submission_id)
    return {
        ((row.left_record_id, row.left_slot), (row.right_record_id, row.right_slot)): row.decision
        for row in connection.execute(query)
    }


def applied_of(
    connection: Connection, firm_id: int, submission_id: int
) -> dict[tuple[Key, Key], float]:
    """The pairs the model holds because of a threshold, with their confidence."""
    m = t.threshold_merge.c
    query = select(t.threshold_merge).where(m.firm_id == firm_id, m.submission_id == submission_id)
    return {
        pair_key((row.left_record_id, row.left_slot), (row.right_record_id, row.right_slot)): float(
            row.confidence
        )
        for row in connection.execute(query)
    }


def listed(
    engine: Engine,
    firm: str,
    submission_id: int | None = None,
    verdict: str | None = None,
    kind: str | None = None,
) -> Listed:
    """The stored candidates of a submission, the latest matched one unless stated."""
    for given, allowed, option in (
        (verdict, t.VERDICTS, "--verdict"),
        (kind, t.MATCH_KINDS, "--kind"),
    ):
        if given is not None and given not in allowed:
            raise SubmissionError(f"{option} takes one of {', '.join(allowed)}, not {given!r}")
    c, e = t.match_candidate.c, t.match_evidence.c
    with engine.connect() as connection:
        if submission_id is None:
            submission_id = latest_matched(connection, firm)
        firm_id = firm_and_submission(connection, firm, submission_id)
        sides = {key(m): _side(m) for m in mentions(connection, firm, submission_id)}
        wanted = [c.firm_id == firm_id, c.submission_id == submission_id]
        wanted += [c.verdict == verdict] if verdict else []
        wanted += [c.kind == kind] if kind else []
        found = connection.execute(select(t.match_candidate).where(*wanted)).all()
        evidence: dict[int, list[Evidence]] = {row.id: [] for row in found}
        for row in connection.execute(
            select(t.match_evidence)
            .join(t.match_candidate, c.id == e.candidate_id)
            .where(e.firm_id == firm_id, *wanted)
            .order_by(e.id)
        ):
            evidence[row.candidate_id].append(
                Evidence(row.fact, row.finding, row.supports, row.strong)
            )
        said = t.match_suggestion.c
        notes = {
            row.candidate_id: f"{row.answer} {float(row.confidence):.2f}: {row.reason}"
            for row in connection.execute(select(t.match_suggestion).where(said.firm_id == firm_id))
        }
        decided = decisions_of(connection, firm_id, submission_id)
        automatic = applied_of(connection, firm_id, submission_id)
    pairs = [
        Pair(
            row.kind,
            sides[row.left_record_id, row.left_slot],
            sides[row.right_record_id, row.right_slot],
            row.rule,
            row.verdict,
            float(row.confidence),
            row.same_group,
            tuple(evidence[row.id]),
            notes.get(row.id, ""),
            row.id,
            decided.get(
                pair_key(
                    (row.left_record_id, row.left_slot), (row.right_record_id, row.right_slot)
                ),
                "",
            ),
            pair_key((row.left_record_id, row.left_slot), (row.right_record_id, row.right_slot))
            in automatic,
        )
        for row in found
    ]
    pairs.sort(
        key=lambda p: (t.VERDICTS.index(p.verdict), -p.confidence, p.kind, p.left.key, p.right.key)
    )
    return Listed(firm, submission_id, tuple(pairs))
