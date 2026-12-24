"""Carry a value written once per block down to the other rows of the block.

The stored cells stay as written; what is filled in is recorded beside them.
"""

from __future__ import annotations

from typing import NamedTuple

from onboardkit.ingest.classify import Role
from onboardkit.ingest.read import Row
from onboardkit.ingest.recognize import Layout

# These end a block: a value is never carried past them.
BLOCK_BREAKS = ("blank", "header", "preamble", "trailer", "ignored")


class Filled(NamedTuple):
    values: dict[str, dict[str, str | int]]  # column header to {"value", "from_row"}
    missing: tuple[str, ...]  # columns left empty because no row above in the block had a value


def fill_down(layout: Layout, rows: list[Row], roles: list[Role]) -> list[Filled]:
    """For each row, what is filled into its empty block columns."""
    results = []
    columns: dict[str, int] = {}
    above: dict[str, tuple[str, int]] = {}
    sheet: str | None = None
    for row, role in zip(rows, roles, strict=True):
        if row.sheet != sheet:
            sheet, columns, above = row.sheet, {}, {}
        filled: dict[str, dict[str, str | int]] = {}
        missing: list[str] = []
        if role.role in BLOCK_BREAKS:
            above = {}
            if role.role == "header":
                cells = [cell.strip() for cell in row.cells]
                columns = {name: cells.index(name) for name in layout.fill_down if name in cells}
        else:
            for name, index in columns.items():
                value = row.cells[index] if index < len(row.cells) else ""
                if value.strip():
                    above[name] = (value, row.number)
                elif name in above:
                    filled[name] = {"value": above[name][0], "from_row": above[name][1]}
                else:
                    missing.append(name)
        results.append(Filled(filled, tuple(missing)))
    return results
