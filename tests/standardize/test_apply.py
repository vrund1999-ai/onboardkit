"""``onboardkit standardize`` against a real database."""

import shutil
from collections.abc import Iterator
from datetime import date
from pathlib import Path

import pytest
from sqlalchemy import select
from typer.testing import CliRunner

from onboardkit.cli import app
from onboardkit.datagen.config import resolve_config
from onboardkit.datagen.pipeline import generate_dataset
from onboardkit.db import migrate
from onboardkit.db.engine import make_engine
from onboardkit.ingest.recognize import load_layouts
from onboardkit.ingest.records import data_rows
from onboardkit.model import tables as t
from onboardkit.standardize.apply import CONVERTERS, Context, column_map, convert

runner = CliRunner()


def run(*arguments: str) -> tuple[int, str]:
    result = runner.invoke(app, list(arguments))
    return result.exit_code, result.output


def test_every_layout_has_a_column_map_of_known_converters() -> None:
    assert set(column_map()) == {layout.name for layout in load_layouts()}
    for columns in column_map().values():
        assert set(columns.values()) <= set(CONVERTERS)


@pytest.mark.parametrize(
    ("converter", "original", "value", "changed"),
    [
        ("quantity", "1.0000", "1.000000", False),
        ("money", "1,234.50", "1234.50", True),
        ("date", "2025-03-30", "2025-03-30", False),
        ("name", "Ann", "Ann", False),
        ("name", "ANN", "Ann", True),
        ("date", "soon", None, False),
        ("money", "", None, False),
    ],
)
def test_a_value_is_marked_changed_only_when_it_differs(
    converter: str, original: str, value: str | None, changed: bool
) -> None:
    result = convert(converter, original, Context(date(2025, 12, 31), None))
    assert (result["value"], result["changed"]) == (value, changed)


@pytest.fixture
def url(test_database_url: str, monkeypatch: pytest.MonkeyPatch) -> Iterator[str]:
    monkeypatch.setenv("ONBOARDKIT_DATABASE_URL", test_database_url)
    migrate.upgrade(test_database_url)
    try:
        yield test_database_url
    finally:
        migrate.downgrade(test_database_url)


def stored(url: str) -> list[tuple[str | None, str | None, object]]:
    engine = make_engine(url)
    try:
        with engine.connect() as connection:
            c = t.source_record.c
            query = select(c.role, c.raw_text, c.standardized).order_by(c.id)
            return [tuple(row) for row in connection.execute(query)]
    finally:
        engine.dispose()


@pytest.mark.db
@pytest.mark.parametrize("preset", ["clean", "typical", "nightmare"])
def test_every_data_row_gets_results_and_the_originals_stay(
    url: str, tmp_path: Path, preset: str
) -> None:
    dataset = generate_dataset(resolve_config(preset, "sample", 3), tmp_path)
    assert run("ingest", str(dataset.path / "exports"), "--firm", "First")[0] == 0
    before = stored(url)
    code, output = run("standardize", "1", "--firm", "First")
    assert code == 0, output
    after = stored(url)
    assert [row[:2] for row in after] == [row[:2] for row in before]
    assert all((results is not None) == (role == "data") for role, _, results in after)
    assert run("standardize", "1", "--firm", "First") == (code, output)
    assert stored(url) == after
    check_every_mapped_column_has_a_result(url)


def check_every_mapped_column_has_a_result(url: str) -> None:
    engine = make_engine(url)
    try:
        with engine.connect() as connection:
            files = t.submission_file.c
            for file_id, firm_id, layout in connection.execute(
                select(files.id, files.firm_id, files.layout)
            ):
                for row in data_rows(connection, firm_id, file_id):
                    results = connection.execute(
                        select(t.source_record.c.standardized).where(
                            t.source_record.c.id == row.record_id
                        )
                    ).scalar_one()
                    assert set(results) == set(column_map()[layout]) & set(row.values)
    finally:
        engine.dispose()


@pytest.mark.db
def test_another_firm_cannot_standardize_the_submission(url: str, tmp_path: Path) -> None:
    for name in ("one", "two"):
        (tmp_path / name).mkdir()
        (tmp_path / name / "c.csv").write_text(f"contact_id,first_name,last_name\n{name},A,B\n")
    assert run("ingest", str(tmp_path / "one"), "--firm", "First")[0] == 0
    assert run("ingest", str(tmp_path / "two"), "--firm", "Second")[0] == 0
    code, output = run("standardize", "1", "--firm", "Second")
    assert code == 1 and "has no submission 1" in output
    assert all(results is None for _, _, results in stored(url))


@pytest.mark.db
def test_without_a_report_date_one_must_be_given(url: str, tmp_path: Path) -> None:
    folder = tmp_path / "in"
    folder.mkdir()
    (folder / "c.csv").write_text(
        "contact_id,first_name,last_name,date_of_birth\n1,ANN,B,03/04/25\n"
    )
    shutil.copy(folder / "c.csv", folder / "notes.txt")
    run("ingest", str(folder), "--firm", "First")
    code, output = run("standardize", "1", "--firm", "First")
    assert code == 1 and "--as-of" in output
    code, output = run(
        "standardize", "1", "--firm", "First", "--as-of", "2025-12-31", "--show-flags"
    )
    assert code == 3 and "not standardized" in output, output
    assert "c.csv row 2, date_of_birth: '03/04/25' (ambiguous_date, two_digit_year)" in output
