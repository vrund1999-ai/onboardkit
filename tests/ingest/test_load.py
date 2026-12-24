"""Every row of every file is stored exactly as written."""

import csv
import json
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest
from openpyxl import load_workbook
from sqlalchemy import Connection, insert, select

from onboardkit.datagen.pipeline import DatasetResult
from onboardkit.ingest.files import scan
from onboardkit.ingest.load import Loaded, load_file, source_system_id
from onboardkit.model import tables as t


@pytest.fixture
def exports(sample_dataset: DatasetResult, tmp_path: Path) -> Path:
    target = tmp_path / "exports"
    shutil.copytree(sample_dataset.path / "exports", target)
    return target


def add(connection: Connection, table: Any, **values: Any) -> int:
    return int(
        connection.execute(insert(table).values(**values).returning(table.c.id)).scalar_one()
    )


def load_all(connection: Connection, folder: Path) -> dict[str, Loaded]:
    firm_id = add(connection, t.firm, name="Test Firm")
    submission_id = add(connection, t.submission, firm_id=firm_id, fingerprint="f")
    results = {}
    for found in scan(folder, {p: "crm" for p in ["bad.csv", "bad.xlsx"] if (folder / p).exists()}):
        source_id = source_system_id(connection, firm_id, str(found.source or "crm"))
        file_id = add(
            connection,
            t.submission_file,
            firm_id=firm_id,
            submission_id=submission_id,
            path=found.path,
            sha256=found.sha256,
            size_bytes=found.size_bytes,
            source_system_id=source_id,
            outcome="pending",
        )
        results[found.path] = load_file(
            connection,
            folder / found.path,
            file=found.path,
            firm_id=firm_id,
            source_id=source_id,
            submission_file_id=file_id,
        )
    return results


def stored(connection: Connection, file: str) -> list[tuple[str | None, int, list[str]]]:
    columns = t.source_record.c
    query = select(columns.sheet, columns.row_number, columns.raw_text).where(columns.file == file)
    found = connection.execute(query.order_by(columns.id))
    return [(sheet, number, json.loads(text)) for sheet, number, text in found]


def independent_read(path: Path) -> list[tuple[str | None, int, list[str]]]:
    """The file's cells read without the code under test (no multi-line records in the exports)."""
    if path.suffix == ".csv":
        with path.open(encoding="utf-8-sig", newline="") as handle:
            return [(None, n, cells) for n, cells in enumerate(csv.reader(handle), 1)]

    def text(value: object) -> str:
        if isinstance(value, datetime):
            return value.date().isoformat()
        return "" if value is None else str(value)

    return [
        (sheet.title, n, [text(v) for v in values])
        for sheet in load_workbook(path, data_only=True).worksheets
        for n, values in enumerate(sheet.iter_rows(values_only=True), 1)
    ]


@pytest.mark.db
def test_every_row_and_cell_is_stored_as_written(database: Connection, exports: Path) -> None:
    results = load_all(database, exports)
    assert {r.outcome for r in results.values()} == {"loaded"}
    for file, result in results.items():
        expected = independent_read(exports / file)
        assert stored(database, file) == expected, file
        assert result.rows == len(expected)
    book = stored(database, "book_of_business/book_of_business.xlsx")
    workbook = load_workbook(exports / "book_of_business/book_of_business.xlsx")
    assert {sheet for sheet, _, _ in book} == set(workbook.sheetnames)


@pytest.mark.db
def test_a_bad_file_is_reported_and_the_others_load(database: Connection, exports: Path) -> None:
    # Good rows first, so the failure happens well after recognition has looked at the file.
    (exports / "bad.csv").write_bytes(b"a,b\n" * 5000 + b"\x81\x8d,1\n")
    (exports / "bad.xlsx").write_bytes(b"PK\x03\x04 truncated")
    results = load_all(database, exports)
    assert results["bad.csv"] == Loaded("unreadable", 0, "not UTF-8, UTF-16 or Windows-1252 text")
    assert results["bad.xlsx"].outcome == "unreadable"
    assert stored(database, "bad.csv") == []
    good = [r for path, r in results.items() if not path.startswith("bad")]
    assert len(good) == 5 and all(r.outcome == "loaded" and r.rows > 0 for r in good)
    outcomes = dict(
        database.execute(select(t.submission_file.c.path, t.submission_file.c.outcome)).all()
    )
    assert outcomes["bad.csv"] == "unreadable" and outcomes["crm/crm_contacts.csv"] == "loaded"


@pytest.mark.db
def test_text_that_looks_like_numbers_is_unchanged(database: Connection, tmp_path: Path) -> None:
    folder = tmp_path / "in"
    folder.mkdir()
    (folder / "a.csv").write_text('contact_id,account_number\n007,"$1,000.50 "\n', encoding="utf-8")
    load_all(database, folder)
    assert stored(database, "a.csv")[1][2] == ["007", "$1,000.50 "]


@pytest.mark.db
def test_a_source_system_is_created_once_per_firm(database: Connection) -> None:
    first = add(database, t.firm, name="One")
    second = add(database, t.firm, name="Two")
    assert source_system_id(database, first, "crm") == source_system_id(database, first, "crm")
    assert source_system_id(database, first, "crm") != source_system_id(database, second, "crm")
