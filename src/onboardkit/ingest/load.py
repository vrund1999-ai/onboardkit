"""Store the rows of a submitted file exactly as written, one file at a time."""

from __future__ import annotations

import json
from itertools import zip_longest
from pathlib import Path
from typing import NamedTuple

from sqlalchemy import Connection, insert, select, update
from sqlalchemy.dialects.postgresql import insert as postgresql_insert

from onboardkit.ingest.classify import Role, classify
from onboardkit.ingest.fill import Filled, fill_down
from onboardkit.ingest.read import Row, UnreadableFileError, read_file
from onboardkit.ingest.recognize import layout_named
from onboardkit.model import tables as t

BATCH = 1000


class Loaded(NamedTuple):
    outcome: str  # "loaded" or "unreadable"
    rows: int
    detail: str
    encoding: str | None = None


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


def _reason(role: Role, filled: Filled) -> str | None:
    if filled.missing:
        return f"no {', '.join(filled.missing)} here or above in its block"
    return role.reason


def _store(
    connection: Connection,
    keys: dict[str, int],
    file: str,
    rows: list[Row],
    marks: list[tuple[Role, Filled]],
) -> None:
    values = [
        {
            **keys,
            "file": file,
            "sheet": row.sheet,
            "row_number": row.number,
            "raw_text": raw_text(row.cells),
            "role": mark[0].role if mark else None,
            "role_reason": _reason(*mark) if mark else None,
            "filled": (mark[1].values or None) if mark else None,
        }
        for row, mark in zip_longest(rows, marks)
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
        rows, encoding = read_file(path)
    except UnreadableFileError as error:
        result = Loaded("unreadable", 0, str(error))
    else:
        keys = {
            "firm_id": firm_id,
            "source_system_id": source_id,
            "submission_file_id": submission_file_id,
        }
        with connection.begin_nested():
            marks: list[tuple[Role, Filled]] = []
            if layout:
                known = layout_named(layout)
                roles = classify(known, rows)
                marks = list(zip(roles, fill_down(known, rows, roles), strict=True))
            _store(connection, keys, file, rows, marks)
        result = Loaded("loaded", len(rows), "", encoding)
    connection.execute(
        update(t.submission_file)
        .where(
            t.submission_file.c.firm_id == firm_id,
            t.submission_file.c.id == submission_file_id,
        )
        .values(outcome=result.outcome, detail=result.detail or None, encoding=result.encoding)
    )
    return result
