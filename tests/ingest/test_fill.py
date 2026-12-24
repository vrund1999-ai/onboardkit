"""Household names written once are carried down their block, and never past it."""

import csv
import json
from collections import defaultdict
from pathlib import Path

import pytest
from sqlalchemy import Connection, Engine, select

from onboardkit.datagen.config import resolve_config
from onboardkit.datagen.pipeline import DatasetResult, generate_dataset
from onboardkit.datagen.standard import standard_config
from onboardkit.db import migrate
from onboardkit.db.engine import make_engine
from onboardkit.ingest.classify import classify
from onboardkit.ingest.fill import Filled, fill_down
from onboardkit.ingest.read import Row, read_rows
from onboardkit.ingest.recognize import layout_named
from onboardkit.ingest.records import data_rows
from onboardkit.ingest.submit import submit
from onboardkit.model import tables as t

BOOK = "book_of_business/book_of_business.xlsx"
LAYOUT = layout_named("book_of_business")


def households(dataset: Path) -> dict[tuple[str, int], str]:
    """(sheet, row) to the household name each data row of the book ends up with."""
    rows = read_rows(dataset / "exports" / BOOK)
    roles = classify(LAYOUT, rows)
    names = {}
    for row, role, filled in zip(rows, roles, fill_down(LAYOUT, rows, roles), strict=True):
        if role.role == "data":
            entry = filled.values.get("Household")
            written = str(entry["value"]) if entry else row.cells[0]
            assert bool(filled.missing) == (not written), row
            names[str(row.sheet), row.number] = written
    return names


def check_against_the_answer_key(dataset: Path) -> None:
    names = households(dataset)
    blocks: dict[tuple[str, str], list[int]] = defaultdict(list)
    with (dataset / "truth" / "provenance.csv").open(encoding="utf-8", newline="") as handle:
        for r in csv.DictReader(handle):
            if r["file"] == BOOK and r["sheet"] != "Archive":
                blocks[r["sheet"], r["household_id"]].append(int(r["row_number"]))
    written = {(sheet, n) for (sheet, _), numbers in blocks.items() for n in numbers}
    assert set(names) == written
    nameless = set()
    for (sheet, household), numbers in blocks.items():
        first = names[sheet, min(numbers)]
        assert {names[sheet, n] for n in numbers} == {first}
        if not first:
            nameless.add(household)
    assert nameless == names_removed_by_the_mess(dataset)


def names_removed_by_the_mess(dataset: Path) -> set[str]:
    """Households whose name the answer key says was blanked on an advisor sheet."""
    lines = (dataset / "truth" / "mess_events.jsonl").read_text(encoding="utf-8").splitlines()
    return {
        event["refs"]["household_id"]
        for event in map(json.loads, lines)
        if event["mess_type"] == "households"
        and event["source"] == "book_of_business"
        and event["table"] == "accounts"
    }


@pytest.mark.parametrize("preset", ["clean", "typical", "nightmare"])
def test_every_book_row_gets_its_households_name(tmp_path: Path, preset: str) -> None:
    result = generate_dataset(resolve_config(preset, "sample", 11), tmp_path)
    check_against_the_answer_key(result.path)


@pytest.mark.slow
def test_the_demo_book_is_filled_completely(tmp_path: Path) -> None:
    check_against_the_answer_key(generate_dataset(standard_config("demo"), tmp_path).path)


def test_a_name_is_never_carried_past_a_blank_row_or_to_another_sheet() -> None:
    header = ["Household", "AcctNo", "Balance"]
    lines = [
        ("A", header),
        ("A", ["Smith, J", "1", "5"]),
        ("A", ["", "2", "5"]),
        ("A", ["", "", ""]),
        ("A", ["", "3", "5"]),
        ("B", header),
        ("B", ["", "4", "5"]),
    ]
    rows = [Row(sheet, n, cells) for n, (sheet, cells) in enumerate(lines, 1)]
    filled = fill_down(LAYOUT, rows, classify(LAYOUT, rows))
    assert filled[2] == Filled({"Household": {"value": "Smith, J", "from_row": 2}}, ())
    assert filled[4] == filled[6] == Filled({}, ("Household",))


def test_other_layouts_fill_nothing(sample_dataset: DatasetResult) -> None:
    for path in sorted((sample_dataset.path / "exports").rglob("*.csv")):
        layout = layout_named(path.stem)
        rows = read_rows(path)
        filled = fill_down(layout, rows, classify(layout, rows))
        assert all(f == Filled({}, ()) for f in filled)


@pytest.fixture
def engine(test_database_url: str) -> Engine:
    return make_engine(test_database_url)


@pytest.mark.db
def test_data_rows_show_filled_values_and_leave_the_cells_alone(
    test_database_url: str, engine: Engine, sample_dataset: DatasetResult
) -> None:
    migrate.upgrade(test_database_url)
    try:
        submission, _ = submit(engine, sample_dataset.path / "exports", "Firm")
        assert submission.complete
        with engine.connect() as connection:
            check_data_rows(connection)
    finally:
        engine.dispose()
        migrate.downgrade(test_database_url)


def check_data_rows(connection: Connection) -> None:
    files = dict(connection.execute(select(t.submission_file.c.path, t.submission_file.c.id)).all())
    firm_id = connection.execute(select(t.firm.c.id)).scalar_one()
    book = data_rows(connection, firm_id, files[BOOK])
    assert book and all(row.values["Household"] for row in book)
    carried = [row for row in book if "Household" in row.filled]
    assert carried
    stored = connection.execute(
        select(t.source_record.c.raw_text, t.source_record.c.filled).where(
            t.source_record.c.id == carried[0].record_id
        )
    ).one()
    assert stored.raw_text.startswith('[""') and stored.filled["Household"]["from_row"]
    assert data_rows(connection, firm_id + 1, files[BOOK]) == []
    contacts = data_rows(connection, firm_id, files["crm/crm_contacts.csv"])
    assert contacts and not any(row.filled for row in contacts)
    assert "first_name" in contacts[0].values
