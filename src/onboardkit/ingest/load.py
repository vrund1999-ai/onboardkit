"""Store the rows of a submitted file exactly as written, one file at a time."""

from __future__ import annotations

import json
from itertools import zip_longest
from pathlib import Path
from typing import NamedTuple

from sqlalchemy import Connection, insert, select, update
from sqlalchemy.dialects.postgresql import insert as postgresql_insert

from onboardkit.ingest.classify import Role, classify
from onboardkit.ingest.read import Row, UnreadableFileError, read_rows
from onboardkit.ingest.recognize import layout_named
from onboardkit.model import tables as t

BATCH = 1000


class Loaded(NamedTuple):
    outcome: str  # "loaded" or "unreadable"
    rows: int
    detail: str


def source_system_id(connection: Connection, firm_id: int, kind: str) -> int:
    """The firm's source system of this kind, created on first use."""
    connection.execute(
        postgresql_insert(t.source_system)
        .values(firm_id=firm_id, kind=kind, name=kind)
        .on_conflict_do_nothing(index_elements=["firm_id", "name"])
    )
    columns = t.source_system.c
    found = connection.execute(
        select(columns.id).where(columns.firm_id == firm_id, columns.name == kind)
    )
    return int(found.scalar_one())


def raw_text(cells: list[str]) -> str:
    """A row's cells as a JSON array, from which they can be recovered exactly."""
    return json.dumps(cells, ensure_ascii=False)


def _store(
    connection: Connection, keys: dict[str, int], file: str, rows: list[Row], roles: list[Role]
) -> None:
    values = [
        {
            **keys,
            "file": file,
            "sheet": row.sheet,
            "row_number": row.number,
            "raw_text": raw_text(row.cells),
            "role": role.role if role else None,
            "role_reason": role.reason if role else None,
        }
        for row, role in zip_longest(rows, roles)
    ]
    for start in range(0, len(values), BATCH):
        connection.execute(insert(t.source_record), values[start : start + BATCH])


def load_file(
    connection: Connection,
    path: Path,
    *,
    file: str,
    firm_id: int,
    source_id: int,
    submission_file_id: int,
    layout: str | None = None,
) -> Loaded:
    """Load every row of ``path`` and record the outcome on its submission file.

    The file is read completely before anything is written, and written inside a savepoint, so a
    file is stored whole or not at all and a bad one leaves the others untouched. With a
    ``layout``, each row is also marked with what it is.
    """
    try:
        rows = read_rows(path)
    except UnreadableFileError as error:
        result = Loaded("unreadable", 0, str(error))
    else:
        keys = {
            "firm_id": firm_id,
            "source_system_id": source_id,
            "submission_file_id": submission_file_id,
        }
        with connection.begin_nested():
            roles = classify(layout_named(layout), rows) if layout else []
            _store(connection, keys, file, rows, roles)
        result = Loaded("loaded", len(rows), "")
    connection.execute(
        update(t.submission_file)
        .where(
            t.submission_file.c.firm_id == firm_id,
            t.submission_file.c.id == submission_file_id,
        )
        .values(outcome=result.outcome, detail=result.detail or None)
    )
    return result
