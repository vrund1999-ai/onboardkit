"""The columns of a stored file that no layout matched: their headers and their values."""

from __future__ import annotations

import json
from typing import NamedTuple

from sqlalchemy import Connection, select

from onboardkit.ingest.files import SubmissionError
from onboardkit.ingest.read import Row
from onboardkit.ingest.recognize import HEADER_SEARCH_ROWS, load_layouts
from onboardkit.ingest.submit import firm_and_submission
from onboardkit.model import tables as t

# Preamble lines have a cell or two; a header row names at least this many columns.
MIN_HEADER_CELLS = 3


class StoredFile(NamedTuple):
    firm_id: int
    file_id: int
    path: str
    source: str
    layout: str | None  # set once a mapping has been approved


class Column(NamedTuple):
    header: str
    values: tuple[str, ...]  # the column's non-empty values, in file order


def source_layouts(source: str) -> list[str]:
    return [layout.name for layout in load_layouts() if layout.source == source]


def stored_file(connection: Connection, firm: str, submission_id: int, path: str) -> StoredFile:
    firm_id = firm_and_submission(connection, firm, submission_id)
    files, systems = t.submission_file.c, t.source_system.c
    found = connection.execute(
        select(files.id, files.layout, files.outcome, systems.kind)
        .select_from(
            t.submission_file.outerjoin(t.source_system, systems.id == files.source_system_id)
        )
        .where(files.firm_id == firm_id, files.submission_id == submission_id, files.path == path)
    ).one_or_none()
    if found is None:
        raise SubmissionError(f"submission {submission_id} has no file {path!r}")
    if found.outcome != "loaded" or found.kind is None:
        raise SubmissionError(
            f"the rows of {path!r} are not stored ({found.outcome}). Submit again and say whose "
            f'export it is: --source "{path}=custodian|crm|book_of_business"'
        )
    return StoredFile(firm_id, int(found.id), path, found.kind, found.layout)


def unmatched_files(connection: Connection, firm_id: int, submission_id: int) -> list[str]:
    """The files of a submission that no layout matched, or that were mapped by a person."""
    files, mappings = t.submission_file.c, t.column_mapping.c
    mapped = select(mappings.submission_file_id).where(mappings.firm_id == firm_id)
    return list(
        connection.execute(
            select(files.path)
            .where(
                files.firm_id == firm_id,
                files.submission_id == submission_id,
                files.layout.is_(None) | files.id.in_(mapped),
            )
            .order_by(files.path)
        ).scalars()
    )


def stored_rows(connection: Connection, found: StoredFile) -> list[tuple[int, Row]]:
    """(source record id, row) for every row of the file, in file order."""
    c = t.source_record.c
    query = (
        select(c.id, c.sheet, c.row_number, c.raw_text)
        .where(c.firm_id == found.firm_id, c.submission_file_id == found.file_id)
        .order_by(c.id)
    )
    return [
        (record, Row(sheet, number, json.loads(text)))
        for record, sheet, number, text in connection.execute(query)
    ]


def _ignored_sheets(source: str) -> set[str]:
    return {
        name.lower()
        for layout in load_layouts()
        if layout.source == source
        for name in layout.ignored_sheets
    }


def columns(found: StoredFile, rows: list[tuple[int, Row]]) -> list[Column]:
    """The file's columns. Sheets that name a column alike share it."""
    ignored = _ignored_sheets(found.source)
    values: dict[str, list[str]] = {}
    sheets: dict[str | None, list[list[str]]] = {}
    for _, row in rows:
        if row.sheet is None or row.sheet.strip().lower() not in ignored:
            sheets.setdefault(row.sheet, []).append([cell.strip() for cell in row.cells])
    for table_rows in sheets.values():
        start = next(
            (
                index
                for index, row in enumerate(table_rows[:HEADER_SEARCH_ROWS])
                if sum(map(bool, row)) >= MIN_HEADER_CELLS
            ),
            None,
        )
        if start is None:
            continue
        header = table_rows[start]
        named = [name for name in header if name]
        if len(named) != len(set(named)):
            raise SubmissionError(f"{found.path!r} has two columns with the same header")
        for name in named:
            values.setdefault(name, [])
        for line in table_rows[start + 1 :]:
            # A line with one cell is a trailer or a note, not a row of the table.
            if line == header or sum(map(bool, line)) < 2:
                continue
            for name, value in zip(header, line, strict=False):
                if name and value:
                    values[name].append(value)
    if not values:
        raise SubmissionError(f"no header row found in {found.path!r}")
    return [Column(name, tuple(found_values)) for name, found_values in values.items()]
