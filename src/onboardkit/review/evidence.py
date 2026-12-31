"""Everything needed to decide one pair, in one place (E26-S2)."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import Connection, Engine, select

from onboardkit.ingest.files import SubmissionError
from onboardkit.ingest.records import DataRow, data_rows
from onboardkit.ingest.submit import find_firm
from onboardkit.matching.mentions import Mention, mentions, reference
from onboardkit.matching.rules import key
from onboardkit.matching.store import Pair, listed
from onboardkit.model import tables as t
from onboardkit.model.log import Entry, history


@dataclass(frozen=True)
class SourceRow:
    where: str
    values: tuple[tuple[str, str], ...]  # column header to the text as submitted
    filled: tuple[str, ...]  # headers taken from a row above


@dataclass(frozen=True)
class Side:
    name: str  # "file:row:slot"
    slot: str
    rows: tuple[SourceRow, ...]  # its own row, then the others that speak of the same contact


@dataclass(frozen=True)
class Shown:
    pair: Pair
    sides: tuple[Side, Side]
    earlier: tuple[Entry, ...]  # what was decided about these two before


def _rows(connection: Connection, firm_id: int, mention: Mention) -> tuple[SourceRow, ...]:
    r = t.source_record.c
    found = []
    by_file: dict[int, dict[int, DataRow]] = {}
    for record in (mention.record_id, *mention.linked):
        where = connection.execute(
            select(r.submission_file_id, r.file, r.sheet, r.row_number).where(
                r.firm_id == firm_id, r.id == record
            )
        ).one()
        if where.submission_file_id not in by_file:
            by_file[where.submission_file_id] = {
                row.record_id: row
                for row in data_rows(connection, firm_id, where.submission_file_id)
            }
        row = by_file[where.submission_file_id][record]
        sheet = f" [{where.sheet}]" if where.sheet else ""
        found.append(
            SourceRow(
                f"{where.file}{sheet} row {where.row_number}",
                tuple(row.values.items()),
                tuple(sorted(row.filled)),
            )
        )
    return tuple(found)


def show(engine: Engine, firm: str, number: int) -> Shown:
    """One candidate of the firm by its number, with both sides' rows."""
    c = t.match_candidate.c
    with engine.connect() as connection:
        firm_id = find_firm(connection, firm)
        submission = connection.execute(
            select(c.submission_id).where(c.firm_id == firm_id, c.id == number)
        ).scalar_one_or_none()
    if submission is None:
        raise SubmissionError(
            f"firm {firm!r} has no candidate {number}; `onboardkit review list` shows their numbers"
        )
    pair = next(p for p in listed(engine, firm, submission).pairs if p.number == number)
    with engine.connect() as connection:
        by_key = {key(m): m for m in mentions(connection, firm, submission)}
        chosen = [by_key[pair.left.key], by_key[pair.right.key]]
        sides = tuple(Side(reference(m), m.slot, _rows(connection, firm_id, m)) for m in chosen)
    names = {side.name for side in sides}
    # A match entry's subject is "kind left = right".
    earlier = tuple(
        entry
        for entry in history(engine, firm, about=sides[0].name)
        if set(entry.subject.partition(" ")[2].split(" = ")) == names
    )
    return Shown(pair, (sides[0], sides[1]), earlier)
