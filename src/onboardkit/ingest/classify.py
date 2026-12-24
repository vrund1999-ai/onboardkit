"""Say what each row of a recognized file is, and why. Rows are never changed or removed."""

from __future__ import annotations

from itertools import groupby
from typing import NamedTuple

from onboardkit.ingest.read import Row
from onboardkit.ingest.recognize import HEADER_SEARCH_ROWS, Layout


class Role(NamedTuple):
    role: str  # one of model.tables.ROW_ROLES
    reason: str | None  # why it is not data; None for data


DATA = Role("data", None)


def find_header(layout: Layout, rows: list[Row]) -> int | None:
    """The position of the header among a sheet's first rows, or None."""
    for index, row in enumerate(rows[:HEADER_SEARCH_ROWS]):
        if layout.headers <= {cell.strip() for cell in row.cells}:
            return index
    return None


def _trimmed(cells: list[str]) -> list[str]:
    trimmed = [cell.strip() for cell in cells]
    while trimmed and not trimmed[-1]:
        trimmed.pop()
    return trimmed


def _is_trailer(layout: Layout, cells: list[str]) -> bool:
    filled = [cell for cell in cells if cell]
    return bool(layout.trailer) and len(filled) == 1 and filled[0].startswith(str(layout.trailer))


def _classify_sheet(layout: Layout, sheet: str | None, rows: list[Row]) -> list[Role]:
    for name, reason in layout.ignored_sheets.items():
        if sheet is not None and sheet.strip().lower() == name.lower():
            return [Role("ignored", reason)] * len(rows)
    header = find_header(layout, rows)
    if header is None:
        return [Role("ignored", "no header row found on this sheet")] * len(rows)
    names = _trimmed(rows[header].cells)
    roles = []
    for index, row in enumerate(rows):
        cells = _trimmed(row.cells)
        if not cells:
            roles.append(Role("blank", "blank row"))
        elif index < header:
            roles.append(Role("preamble", "above the header"))
        elif index == header:
            roles.append(Role("header", "column names"))
        elif cells == names:
            roles.append(Role("header", "the column names repeated"))
        elif _is_trailer(layout, cells):
            roles.append(Role("trailer", "trailer line"))
        else:
            roles.append(DATA)
    return roles


def classify(layout: Layout, rows: list[Row]) -> list[Role]:
    """One role for each row, in the order given (the rows of a sheet must be together)."""
    roles: list[Role] = []
    for sheet, group in groupby(rows, key=lambda row: row.sheet):
        roles += _classify_sheet(layout, sheet, list(group))
    return roles
