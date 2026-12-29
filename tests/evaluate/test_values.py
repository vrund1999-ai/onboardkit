"""Every standardized value gets one outcome against the answer key (E16-S2)."""

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import Engine, select, update
from typer.testing import CliRunner

from onboardkit.cli import app
from onboardkit.datagen.config import resolve_config
from onboardkit.datagen.pipeline import DatasetResult, generate_dataset
from onboardkit.db import migrate
from onboardkit.db.engine import make_engine
from onboardkit.evaluate.answers import Row, read_answer_key
from onboardkit.evaluate.expected import BOOK, CUSTODIAN, Expected
from onboardkit.evaluate.values import (
    CORRECT,
    FLAGGED,
    SOURCE_DIFFERS,
    WRONG,
    Values,
    outcome,
    score_values,
)
from onboardkit.ingest.submit import submit
from onboardkit.model import tables as t
from onboardkit.standardize.apply import standardize

FIRM = "First"


@pytest.fixture(scope="module")
def answers(sample_dataset: DatasetResult) -> tuple[Expected, list[Row]]:
    return Expected(sample_dataset.path), list(read_answer_key(sample_dataset.path).rows.values())


def account_row(expected: Expected, rows: list[Row], source: str, *kinds: str) -> Row:
    """A row of ``source`` about an account of one of ``kinds`` that nothing was changed on."""
    changed = {uid for uid, _ in expected.said}
    for row in rows:
        usable = row.source == source and row.account and row.uid not in changed
        if usable and (not kinds or expected.accounts[row.account].account_type.value in kinds):
            return row
    raise AssertionError(f"no {source} row about {kinds}")


def scored(
    expected: Expected, row: Row, concept: str, original: str, value: Any, *flags: str
) -> str | None:
    result = {"value": value, "flags": list(flags)}
    return outcome(expected, concept, 0, row, row, original, result)


def test_ira_is_correct_in_the_book_of_business_only(
    answers: tuple[Expected, list[Row]],
) -> None:
    expected, rows = answers
    for source, result in ((BOOK, CORRECT), (CUSTODIAN, WRONG)):
        row = account_row(expected, rows, source, "traditional_ira", "rollover_ira")
        assert scored(expected, row, "account.type", "IRA", "ira") == result


def test_a_household_is_labelled_as_the_book_labels_it(
    answers: tuple[Expected, list[Row]],
) -> None:
    expected, rows = answers
    row = account_row(expected, rows, BOOK)
    (label,) = expected.truth("household.name", 0, row)
    assert "," in label
    assert scored(expected, row, "household.name", label, label) == CORRECT
    assert scored(expected, row, "household.name", label, label.upper()) == WRONG


def test_case_is_ignored_only_where_the_source_writes_in_capitals(
    answers: tuple[Expected, list[Row]],
) -> None:
    expected, rows = answers
    custodian = account_row(expected, rows, CUSTODIAN)
    (title,) = expected.truth("account.registration", 0, custodian)
    shouted = title.upper()
    assert scored(expected, custodian, "account.registration", shouted, shouted) == CORRECT
    book = account_row(expected, rows, BOOK)
    (advisor,) = expected.truth("household.advisor", 0, book)
    assert scored(expected, book, "household.advisor", advisor, advisor.upper()) == WRONG


def test_the_outcome_of_a_value_that_differs(answers: tuple[Expected, list[Row]]) -> None:
    expected, rows = answers
    row = account_row(expected, rows, BOOK)
    stated = expected.book_balance(row.account)
    # The book's own rounding is the source's; any other figure is the pipeline's mistake.
    assert scored(expected, row, "account.balance", stated, stated) == SOURCE_DIFFERS
    assert scored(expected, row, "account.balance", stated, "1.00") == WRONG
    assert scored(expected, row, "account.balance", stated, "1.00", "approximate") == FLAGGED
    assert scored(expected, row, "account.balance", stated, None) == WRONG  # lost
    assert scored(expected, row, "account.balance", "a lot", None, "unreadable") == FLAGGED


def test_a_change_of_format_never_excuses_a_value(
    answers: tuple[Expected, list[Row]], sample_dataset: DatasetResult
) -> None:
    expected, _ = answers
    lines = (sample_dataset.path / "truth" / "mess_events.jsonl").read_text(encoding="utf-8")
    formats = [e for e in map(json.loads, lines.splitlines()) if e["effect"] == "format_variant"]
    assert len(formats) > 10
    for event in formats:
        for uid in event["row_uids"]:
            assert event["after"] not in expected.said.get((uid, event["concept"]), [])


@pytest.fixture
def engine(test_database_url: str, monkeypatch: pytest.MonkeyPatch) -> Iterator[Engine]:
    monkeypatch.setenv("ONBOARDKIT_DATABASE_URL", test_database_url)
    migrate.upgrade(test_database_url)
    opened = make_engine(test_database_url)
    try:
        yield opened
    finally:
        opened.dispose()
        migrate.downgrade(test_database_url)


def score(engine: Engine, dataset: Path) -> tuple[int, Values]:
    submission, _ = submit(engine, dataset / "exports", FIRM)
    standardize(engine, FIRM, submission.id)
    return submission.id, score_values(engine, FIRM, submission.id, dataset)


def cells_with_text(engine: Engine, dataset: Path) -> int:
    """Cells of data rows with text, in a column the key maps to a fact, counted from storage."""
    columns = Expected(dataset).columns
    r = t.source_record.c
    total = 0
    with engine.connect() as connection:
        query = select(r.file, r.sheet, r.raw_text, r.filled, r.role).order_by(r.id)
        headers: dict[tuple[str, str], list[str]] = {}
        for file, sheet, text, filled, role in connection.execute(query):
            at = (file, sheet or "")
            if role == "header":
                headers[at] = [cell.strip() for cell in json.loads(text)]
            if role != "data":
                continue
            values = dict(zip(headers[at], json.loads(text), strict=False))
            values |= {name: entry["value"] for name, entry in (filled or {}).items()}
            for name, value in values.items():
                concept, _ = columns.get((*at, name), ("", 0))
                skipped = ("meta.notes", "meta.review_date", "holding.price", "")
                total += concept not in skipped and bool(str(value).strip())
    return total


@pytest.mark.db
@pytest.mark.parametrize("preset", ["clean", "typical", "nightmare"])
def test_every_cell_has_one_outcome_and_none_is_wrong(
    engine: Engine, tmp_path: Path, preset: str
) -> None:
    dataset = generate_dataset(resolve_config(preset, "sample", 42), tmp_path).path
    _, values = score(engine, dataset)
    assert values.totals.total() + values.without_truth == cells_with_text(engine, dataset)
    assert values.wrong == ()
    if preset == "clean":
        assert values.totals[CORRECT] == values.totals.total() > 3000
        assert values.without_truth == 0
    else:
        assert values.totals[SOURCE_DIFFERS] > 0


@pytest.mark.db
def test_an_altered_value_is_reported_with_its_cell(
    engine: Engine, sample_dataset: DatasetResult
) -> None:
    number, before = score(engine, sample_dataset.path)
    r = t.source_record.c
    with engine.begin() as connection:
        row = connection.execute(
            select(r.id, r.row_number, r.standardized)
            .where(r.file == "crm/crm_contacts.csv", r.role == "data")
            .order_by(r.id)
        ).first()
        assert row
        altered = row.standardized | {"email": {"value": "someone@else.test", "flags": []}}
        connection.execute(
            update(t.source_record).where(r.id == row.id).values(standardized=altered)
        )
    after = score_values(engine, FIRM, number, sample_dataset.path)
    (wrong,) = after.wrong
    assert wrong.where == f"crm/crm_contacts.csv row {row.row_number}, email"
    assert wrong.read == "someone@else.test"
    assert after.totals[WRONG] == before.totals[WRONG] + 1

    printed = CliRunner().invoke(
        app, ["score", str(number), str(sample_dataset.path), "--firm", FIRM]
    )
    assert printed.exit_code == 0, printed.output
    assert "wrong values: 1" in printed.output
    assert "read as someone@else.test, expected" in printed.output
