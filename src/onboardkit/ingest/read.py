"""Read CSV and Excel files as rows of text, without interpreting anything."""

from __future__ import annotations

import csv
import zipfile
from collections.abc import Iterator
from datetime import date, datetime, time
from itertools import islice
from pathlib import Path
from typing import NamedTuple

from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException


class Row(NamedTuple):
    sheet: str | None
    number: int  # the line a CSV record starts on, or the worksheet row
    cells: list[str]


class UnreadableFileError(Exception):
    """A file that cannot be read; the message says why in words a user can act on."""


def _cell_text(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.date().isoformat() if value.time() == time() else value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    return str(value)


def _csv_rows(path: Path, limit: int | None) -> Iterator[Row]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.reader(handle, strict=True)
        start = 1
        for cells in islice(reader, limit):
            yield Row(None, start, cells)
            start = reader.line_num + 1


def _workbook_rows(path: Path, limit: int | None) -> Iterator[Row]:
    workbook = load_workbook(path, read_only=True, data_only=True)
    try:
        for sheet in workbook.worksheets:
            for number, values in enumerate(islice(sheet.iter_rows(values_only=True), limit), 1):
                yield Row(sheet.title, number, [_cell_text(v) for v in values])
    finally:
        workbook.close()


def read_rows(path: Path, limit: int | None = None) -> list[Row]:
    """Every row of every sheet, or the first ``limit`` rows of each.

    A file is read completely or not at all: any failure raises :class:`UnreadableFileError`.
    """
    suffix = path.suffix.lower()
    if suffix not in (".csv", ".xlsx"):
        raise UnreadableFileError("not a CSV or Excel (.xlsx) file")
    reader = _csv_rows if suffix == ".csv" else _workbook_rows
    try:
        return list(reader(path, limit))
    except UnicodeDecodeError as error:
        raise UnreadableFileError("not UTF-8 text") from error
    except csv.Error as error:
        raise UnreadableFileError(f"not a well-formed CSV file: {error}") from error
    except (zipfile.BadZipFile, InvalidFileException, KeyError, ValueError) as error:
        raise UnreadableFileError("not a readable Excel workbook") from error
    except OSError as error:
        raise UnreadableFileError(f"cannot open: {error.strerror or error}") from error
