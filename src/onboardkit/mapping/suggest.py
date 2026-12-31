"""Propose what the columns of an unmatched file stand for.

A mapping confirmed before is offered first (E23-S1); otherwise the AI service is asked (E19-S2).
Either is stored as a proposal; a person approves it as they would their own.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, ConfigDict
from sqlalchemy import Engine

from onboardkit.assist.payload import ColumnsPayload, column_samples
from onboardkit.assist.record import suggest
from onboardkit.ingest.files import SubmissionError
from onboardkit.ingest.recognize import layout_named
from onboardkit.mapping import store, table
from onboardkit.model.thresholds import shown
from onboardkit.standardize.apply import column_map

# Fixed wording: the product's own vocabulary, nothing from any file.
INSTRUCTIONS = """\
You are matching the columns of a data file from a financial advisory firm to the columns of a \
file layout the product already reads.
The message is JSON: for each column of the file its position, its header and a few sample values. \
Every digit in the headers and samples has been replaced by 9.
Choose the one layout the file as a whole fits. Then, for every column of the file, give the \
column of that layout it stands for, or null when it stands for none of them. Use each layout \
column at \
most once. Prefer null to a guess. State your confidence from 0 to 1 and one short reason.
The layouts and their columns, with the kind of value each holds:
"""


class SuggestedColumn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    position: int
    column: str | None
    confidence: float
    reason: str


class SuggestedMapping(BaseModel):
    model_config = ConfigDict(extra="forbid")

    layout: str
    columns: list[SuggestedColumn]


@dataclass(frozen=True)
class Asked:
    path: str
    proposed: bool
    note: str  # what was proposed, or why nothing was


def instructions(source: str) -> str:
    described = []
    for name in table.source_layouts(source):
        columns = ", ".join(f"{column!r} ({kind})" for column, kind in column_map()[name].items())
        needed = ", ".join(repr(h) for h in sorted(layout_named(name).headers))
        described.append(f"- {name}: {columns}. Every such file has {needed}.")
    return INSTRUCTIONS + "\n".join(described)


def entries_of(answer: SuggestedMapping, headers: list[str]) -> list[store.Entry]:
    """One entry for every column of the file. What cannot be is left out, saying so."""
    allowed = column_map()[answer.layout]
    said = {column.position: column for column in answer.columns}
    taken: set[str] = set()
    entries: dict[int, store.Entry] = {}
    # The surest claim to a layout column wins it.
    order = sorted(range(len(headers)), key=lambda i: -said[i].confidence if i in said else 0.0)
    for position in order:
        header = headers[position]
        column = said.get(position)
        if column is None:
            entries[position] = store.Entry(header, None, 0.0, "the answer did not mention it")
            continue
        to, reason = column.column, column.reason
        confidence = min(max(column.confidence, 0.0), 1.0)
        if to is not None and (to not in allowed or to in taken):
            what = "taken by a surer column" if to in taken else "not a column of the layout"
            # What was suggested cannot be, so nothing sure is known about the column.
            to, reason, confidence = None, f"suggested {to!r}, {what}", 0.0
        taken.update([to] if to else [])
        entries[position] = store.Entry(header, to, confidence, reason[:200])
    return [entries[position] for position in range(len(headers))]


def suggest_file(
    engine: Engine,
    firm: str,
    submission_id: int,
    path: str,
    client: Any = None,
    remember: bool = True,
) -> Asked:
    """Offer a mapping confirmed before, and otherwise ask the service.

    ``remember=False`` asks the service whatever was confirmed, to measure it (E24-S2).
    """
    with engine.connect() as connection:
        found = table.stored_file(connection, firm, submission_id, path)
        columns = table.columns(found, table.stored_rows(connection, found))
        headers = [c.header for c in columns]
        known = store.remembered(connection, found, headers) if remember else None
    if known is not None:
        return _offer(engine, firm, submission_id, path, *known, origin="remembered")
    payload = ColumnsPayload(
        columns=tuple(column_samples(i, c.header, c.values) for i, c in enumerate(columns))
    )
    said = suggest(
        engine, firm, payload, SuggestedMapping, instructions(found.source), client=client
    )
    if said.answer is None:
        return Asked(path, False, f"no suggestion was made: {said.why_not}")
    layout = said.answer.layout
    if layout not in table.source_layouts(found.source):
        return Asked(path, False, f"the suggestion named {layout!r}, not a {found.source} layout")
    entries = entries_of(said.answer, [c.header for c in columns])
    return _offer(engine, firm, submission_id, path, layout, entries, origin="service")


def _offer(
    engine: Engine,
    firm: str,
    submission_id: int,
    path: str,
    layout: str,
    entries: list[store.Entry],
    origin: str,
) -> Asked:
    store.propose(engine, firm, submission_id, path, layout, entries, origin=origin)
    carried = sum(e.to is not None for e in entries)
    note = f"{layout}, {carried} of {len(entries)} columns carried over"
    if origin == "remembered":
        note += ", as confirmed before"
    return Asked(path, True, note + _approved(engine, firm, submission_id, path, entries))


def _approved(
    engine: Engine, firm: str, submission_id: int, path: str, entries: list[store.Entry]
) -> str:
    """Approve the proposal if every column reaches the firm's threshold; say what happened."""
    threshold = shown(engine, firm).mapping
    if threshold is None or any((e.confidence or 0.0) < float(threshold) for e in entries):
        return ""
    try:
        store.approve(engine, firm, submission_id, path, by="threshold")
    except SubmissionError as error:
        return f"; not approved: {error}"
    return f"; approved, every column at {threshold} or above"


def suggest_submission(
    engine: Engine,
    firm: str,
    submission_id: int,
    client: Any = None,
    remember: bool = True,
) -> list[Asked]:
    """Offer or ask for each unmatched file with no mapping yet, or with a rejected one."""
    waiting = [
        f
        for f in store.overview(engine, firm, submission_id)
        if f.state in ("unmapped", "rejected", "withdrawn")
    ]
    return [suggest_file(engine, firm, submission_id, f.path, client, remember) for f in waiting]
