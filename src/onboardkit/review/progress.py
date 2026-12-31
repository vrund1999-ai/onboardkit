"""How far a firm's review is: what is resolved, what remains, what blocks it (E31-S1)."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

from sqlalchemy import Engine, func, select

from onboardkit.ingest.files import SubmissionError
from onboardkit.ingest.submit import find_firm
from onboardkit.matching.store import listed
from onboardkit.model import tables as t
from onboardkit.review.conflicts import conflicts
from onboardkit.review.queue import review_queue


@dataclass(frozen=True)
class Progress:
    submission_id: int
    approved: int
    rejected: int
    by_threshold: int
    waiting: int
    files_waiting: int
    disagreements: int
    blockers: tuple[str, ...]  # what stands between this review and being complete

    @property
    def resolved(self) -> int:
        return self.approved + self.rejected + self.by_threshold


def _state(engine: Engine, firm: str) -> tuple[int, bool, bool]:
    """(the latest submission, whether it is standardized, whether it is matched)."""
    s, r, c = t.submission.c, t.source_record.c, t.match_candidate.c
    with engine.connect() as connection:
        firm_id = find_firm(connection, firm)
        latest = connection.execute(
            select(func.max(s.id)).where(s.firm_id == firm_id)
        ).scalar_one_or_none()
        if latest is None:
            raise SubmissionError(f"firm {firm!r} has submitted nothing")
        files = select(t.submission_file.c.id).where(
            t.submission_file.c.firm_id == firm_id, t.submission_file.c.submission_id == latest
        )
        standardized = select(r.id).where(
            r.firm_id == firm_id, r.submission_file_id.in_(files), r.standardized.is_not(None)
        )
        matched = select(c.id).where(c.firm_id == firm_id, c.submission_id == latest)
        return (
            latest,
            connection.execute(standardized.limit(1)).first() is not None,
            connection.execute(matched.limit(1)).first() is not None,
        )


def _counted(count: int, noun: str, verb: str) -> str:
    return f"{count} {noun}{'' if count == 1 else 's'} {verb}{'s' if count == 1 else ''}"


def progress(engine: Engine, firm: str) -> Progress:
    number, standardized, matched = _state(engine, firm)
    said: Counter[str] = Counter()
    if matched:
        for pair in listed(engine, firm, number, kind="person").pairs:
            if pair.verdict != "different" or pair.decision:
                said[pair.decision or ("threshold" if pair.by_threshold else "waiting")] += 1
    files = len(review_queue(engine, firm, limit=1).files)
    flags = len(conflicts(engine, firm))
    blockers = []
    if files:
        blockers.append(_counted(files, "file", "wait") + " for a mapping")
    if not standardized:
        blockers.append(f"submission {number} is not standardized")
    elif not matched:
        blockers.append(f"submission {number} is not matched")
    if said["waiting"]:
        blockers.append(_counted(said["waiting"], "person pair", "wait") + " for a decision")
    if flags:
        blockers.append(_counted(flags, "disagreement", "wait") + " for a lead")
    return Progress(
        number,
        said["approved"],
        said["rejected"],
        said["threshold"],
        said["waiting"],
        files,
        flags,
        tuple(blockers),
    )
