"""Read a file's data rows back by column name, with filled values applied and marked."""

from __future__ import annotations

import json
from typing import NamedTuple

from sqlalchemy import Connection, select

from onboardkit.ingest.mapped import approved_names, translated
from onboardkit.model import tables as t


class DataRow(NamedTuple):
    record_id: int  # the source_record, for lineage
    sheet: str | None
    row_number: int
    values: dict[str, str]  # column header to the text, filled values included
    filled: dict[str, int]  # each header filled in from above, to the row that states it


def data_rows(connection: Connection, firm_id: int, submission_file_id: int) -> list[DataRow]:
    """The data rows of one submitted file, in file order."""
    records = t.source_record.c
    query = (
        select(
            records.id,
            records.sheet,
            records.row_number,
            records.role,
            records.raw_text,
            records.filled,
        )
        .where(records.firm_id == firm_id, records.submission_file_id == submission_file_id)
        .order_by(records.id)
    )
    headers: dict[str | None, list[str]] = {}
    found = []
    mapped = approved_names(connection, firm_id, submission_file_id)
    for record_id, sheet, number, role, text, filled in connection.execute(query):
        if role == "header":
            headers[sheet] = translated([cell.strip() for cell in json.loads(text)], mapped)
        elif role == "data":
            names = headers[sheet]
            cells = json.loads(text)
            cells += [""] * (len(names) - len(cells))
            values = {name: cell for name, cell in zip(names, cells, strict=False) if name}
            applied = filled or {}
            values.update({name: str(entry["value"]) for name, entry in applied.items()})
            from_rows = {name: int(entry["from_row"]) for name, entry in applied.items()}
            found.append(DataRow(record_id, sheet, number, values, from_rows))
    return found
