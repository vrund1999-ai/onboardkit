"""The permanent record of decisions: who decided what, when and why (E25-S1).

Entries are only ever added; the database refuses to change or delete one.
"""

from __future__ import annotations

import getpass
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import Connection, Engine, insert, select

from onboardkit.ingest.submit import find_firm
from onboardkit.model import tables as t

THRESHOLD = "threshold"  # who decided, when a firm's threshold did


@dataclass(frozen=True)
class Entry:
    at: datetime
    who: str
    action: str
    subject: str
    why: str | None
    was: str | None  # what the decision replaced, when it replaced one
    number: int = 0  # the entry's own, in the order made
    submission: int | None = None


def reviewer(who: str | None) -> str:
    """Who is deciding: as named, else the account the command runs under."""
    if who and who.strip():
        return " ".join(who.split())
    try:
        return getpass.getuser()
    except (KeyError, OSError):
        return "unknown"


def record(
    connection: Connection,
    firm_id: int,
    action: str,
    subjects: Sequence[tuple[str, int | None, str | None]],
    who: str | None = None,
    why: str | None = None,
) -> None:
    """Add one entry for each (subject, submission, what it replaces), in the caller's work."""
    if not subjects:
        return
    by = reviewer(who)
    said = " ".join(why.split()) if why and why.strip() else None
    connection.execute(
        insert(t.decision_log),
        [
            {
                "firm_id": firm_id,
                "submission_id": submission,
                "reviewer": by,
                "action": action,
                "subject": subject,
                "reason": said,
                "previous": previous,
            }
            for subject, submission, previous in subjects
        ],
    )


def history(engine: Engine, firm: str, about: str | None = None) -> list[Entry]:
    """The firm's decisions, oldest first; ``about`` keeps those whose subject contains it."""
    c = t.decision_log.c
    with engine.connect() as connection:
        query = select(t.decision_log).where(c.firm_id == find_firm(connection, firm))
        if about:
            query = query.where(c.subject.contains(about, autoescape=True))
        rows: Any = connection.execute(query.order_by(c.id))
        return [
            Entry(
                r.decided_at,
                r.reviewer,
                r.action,
                r.subject,
                r.reason,
                r.previous,
                r.id,
                r.submission_id,
            )
            for r in rows
        ]
