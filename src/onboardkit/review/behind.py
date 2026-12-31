"""The decisions about the rows behind a traced value (E31-S2)."""

from __future__ import annotations

import re

from sqlalchemy import Engine, select

from onboardkit.ingest.submit import find_firm
from onboardkit.lineage.values import Trace
from onboardkit.model import log
from onboardkit.model import tables as t

# A mention is named "file:row:slot", with "[sheet]" after the file.
_ROW = re.compile(r"^(.*):(\d+):[^:]+$")


def _rows(subject: str) -> set[tuple[str, int]]:
    """The (file with sheet, row) each side of a match entry's subject names."""
    sides = subject.partition(" ")[2].split(" = ")
    return {(found[1], int(found[2])) for side in sides if (found := _ROW.match(side))}


def decisions_behind(engine: Engine, firm: str, trace: Trace) -> list[log.Entry]:
    """Entries about a row or file the trace cites, for the submission in the model."""
    s = t.submission.c
    with engine.connect() as connection:
        firm_id = find_firm(connection, firm)
        held = connection.execute(
            select(s.id).where(s.firm_id == firm_id, s.in_model)
        ).scalar_one_or_none()
    rows = {(f"{o.file}[{o.sheet}]" if o.sheet else o.file, o.row_number) for o in trace.origins}
    files = {o.file for o in trace.origins}

    def about(entry: log.Entry) -> bool:
        if entry.subject.startswith("mapping of "):
            path = entry.subject.removeprefix("mapping of ").rsplit(" as ", 1)[0]
            return path in files
        return bool(_rows(entry.subject) & rows)

    return [e for e in log.history(engine, firm) if e.submission == held and about(e)]
