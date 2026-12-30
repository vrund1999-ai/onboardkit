"""The names a person has approved for the columns of a file no layout matched (E19-S1).

The stored rows keep the file's own headers. Whatever reads a row by column name translates
through this, so that the rest of the product sees the names of the layout the file stands for.
"""

from __future__ import annotations

from sqlalchemy import Connection, select

from onboardkit.model import tables as t


def approved_names(
    connection: Connection, firm_id: int, submission_file_id: int
) -> dict[str, str] | None:
    """File header to layout header, or None for a file read by its own headers.

    A column that is not carried over is not listed.
    """
    c = t.column_mapping.c
    found = connection.execute(
        select(c.columns).where(
            c.firm_id == firm_id,
            c.submission_file_id == submission_file_id,
            c.status == "approved",
        )
    ).scalar()
    if found is None:
        return None
    return {entry["header"]: entry["to"] for entry in found if entry["to"] is not None}


def translated(header: list[str], names: dict[str, str] | None) -> list[str]:
    """A header row as the rest of the product names it; "" for a column not carried over."""
    return header if names is None else [names.get(cell, "") for cell in header]
