"""The rows marked as data are exactly the rows that hold records."""

import csv
from pathlib import Path

import pytest

from onboardkit.datagen.config import resolve_config
from onboardkit.datagen.pipeline import DatasetResult, generate_dataset
from onboardkit.ingest.classify import DATA, Role, classify
from onboardkit.ingest.read import Row, read_rows
from onboardkit.ingest.recognize import layout_named, recognize


def data_rows(exports: Path) -> set[tuple[str, str, int]]:
    """(file, sheet, row) of every row classified as data."""
    found = set()
    for path in sorted(p for p in exports.rglob("*") if p.is_file()):
        rows = read_rows(path)
        roles = classify(layout_named(str(recognize(path).layout)), rows)
        assert len(roles) == len(rows)
        assert all(role.reason for role in roles if role != DATA)
        name = path.relative_to(exports).as_posix()
        found |= {
            (name, r.sheet or "", r.number)
            for r, role in zip(rows, roles, strict=True)
            if role == DATA
        }
    return found


def answer_key_rows(dataset: Path) -> set[tuple[str, str, int]]:
    with (dataset / "truth" / "provenance.csv").open(encoding="utf-8", newline="") as handle:
        return {
            (r["file"], r["sheet"], int(r["row_number"]))
            for r in csv.DictReader(handle)
            if r["sheet"] != "Archive"
        }


@pytest.mark.parametrize("preset", ["clean", "typical", "nightmare"])
@pytest.mark.parametrize("seed", [3, 42])
def test_data_rows_are_exactly_the_answer_keys_rows(tmp_path: Path, preset: str, seed: int) -> None:
    result = generate_dataset(resolve_config(preset, "sample", seed), tmp_path)
    assert data_rows(result.path / "exports") == answer_key_rows(result.path)


def test_the_side_sheets_are_ignored_and_every_advisor_sheet_is_read(
    sample_dataset: DatasetResult,
) -> None:
    rows = read_rows(sample_dataset.path / "exports" / "book_of_business" / "book_of_business.xlsx")
    roles = classify(layout_named("book_of_business"), rows)
    by_sheet: dict[str, set[str]] = {}
    for row, role in zip(rows, roles, strict=True):
        by_sheet.setdefault(str(row.sheet), set()).add(role.role)
    assert by_sheet.pop("Summary") == {"ignored"} == by_sheet.pop("Archive")
    assert by_sheet and all({"preamble", "header", "data"} <= found for found in by_sheet.values())


def rows_of(*lines: list[str], sheet: str | None = None) -> list[Row]:
    return [Row(sheet, n, cells) for n, cells in enumerate(lines, 1)]


HEADER = ["Acct #", "Account Title", "Market Value"]


def test_a_moved_header_repeats_blanks_and_trailers() -> None:
    rows = rows_of(
        ["Title"],
        [],
        ["Report date: 12/31/2025"],
        ["extra title"],
        HEADER,
        ["MC1", "A", "1"],
        ["", "", ""],
        [*HEADER, ""],
        ["Total records: 1"],
        ["Total records: 1", "not a trailer"],
    )
    roles = [r.role for r in classify(layout_named("custodian_accounts"), rows)]
    assert roles == [
        "preamble", "blank", "preamble", "preamble", "header",
        "data", "blank", "header", "trailer", "data",
    ]  # fmt: skip


def test_a_sheet_without_a_header_is_ignored_with_a_reason() -> None:
    rows = rows_of(["just", "notes"], sheet="Scratch")
    assert classify(layout_named("book_of_business"), rows) == [
        Role("ignored", "no header row found on this sheet")
    ]
