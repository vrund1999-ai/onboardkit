"""Read CSV and Excel files as rows of text, without interpreting anything."""

from __future__ import annotations

import codecs
import csv
import io
import re
import zipfile
from collections.abc import Iterator
from datetime import date, datetime, time
from decimal import Decimal
from itertools import islice
from pathlib import Path
from typing import NamedTuple

from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException


class Row(NamedTuple):
    sheet: str | None
    number: int  # the line a CSV record starts on, or the worksheet row
    cells: list[str]


FALLBACK_ENCODING = "windows-1252"
_ZEROS = re.compile(r"0+")


class FileRows(NamedTuple):
    rows: list[Row]
    encoding: str | None  # how a text file was decoded; None for a workbook


class UnreadableFileError(Exception):
    """A file that cannot be read; the message says why in words a user can act on."""


def _cell_text(value: object, number_format: str | None = None) -> str:
    """A worksheet value as text, keeping what a person sees for dates and identifiers."""
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.date().isoformat() if value.time() == time() else value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, int | float) and not isinstance(value, bool):
        number = Decimal(repr(value))
        if number == number.to_integral_value():
            whole = str(int(number))
            # A format of only zeros pads with leading zeros, as for an account number.
            if number_format and _ZEROS.fullmatch(number_format) and number >= 0:
                return whole.zfill(len(number_format))
            return whole
        return f"{number:f}"
    return str(value)


def _decode(data: bytes) -> tuple[str, str]:
    """The text of a CSV file and the encoding that produced it."""
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        attempts = [("utf-16", "utf-16")]
    else:
        attempts = [("utf-8-sig", "utf-8"), ("cp1252", FALLBACK_ENCODING)]
    for codec, name in attempts:
        try:
            text = data.decode(codec)
        except UnicodeDecodeError:
            continue
        if "\x00" in text:
            raise UnreadableFileError("not a text file (it holds NUL characters)")
        return text, name
    raise UnreadableFileError("not UTF-8, UTF-16 or Windows-1252 text")


def _csv_rows(text: str, limit: int | None) -> Iterator[Row]:
    reader = csv.reader(io.StringIO(text, newline=""), strict=True)
    start = 1
    for cells in islice(reader, limit):
        yield Row(None, start, cells)
        start = reader.line_num + 1


def _workbook_rows(path: Path, limit: int | None) -> Iterator[Row]:
    workbook = load_workbook(path, read_only=True, data_only=True)
    try:
        for sheet in workbook.worksheets:
            for number, cells in enumerate(islice(sheet.iter_rows(), limit), 1):
                yield Row(
                    sheet.title,
                    number,
                    [_cell_text(c.value, getattr(c, "number_format", None)) for c in cells],
                )
    finally:
        workbook.close()


def read_file(path: Path, limit: int | None = None) -> FileRows:
    """Every row of every sheet, or the first ``limit`` rows of each, and the text encoding.

    A file is read completely or not at all: any failure raises :class:`UnreadableFileError`.
    """
    suffix = path.suffix.lower()
    if suffix not in (".csv", ".xlsx"):
        raise UnreadableFileError("not a CSV or Excel (.xlsx) file")
    try:
        if suffix == ".csv":
            text, encoding = _decode(path.read_bytes())
            return FileRows(list(_csv_rows(text, limit)), encoding)
        return FileRows(list(_workbook_rows(path, limit)), None)
    except csv.Error as error:
        raise UnreadableFileError(f"not a well-formed CSV file: {error}") from error
    except (zipfile.BadZipFile, InvalidFileException, KeyError, ValueError) as error:
        raise UnreadableFileError("not a readable Excel workbook") from error
    except OSError as error:
        raise UnreadableFileError(f"cannot open: {error.strerror or error}") from error


def read_rows(path: Path, limit: int | None = None) -> list[Row]:
    """The rows of :func:`read_file`."""
    return read_file(path, limit).rows
