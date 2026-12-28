"""What became of each row, for every row of every preset."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from typer.testing import CliRunner

from onboardkit.cli import app
from onboardkit.datagen.config import resolve_config
from onboardkit.datagen.pipeline import generate_dataset
from onboardkit.db import migrate
from onboardkit.db.engine import make_engine
from onboardkit.lineage.rows import NOT_STANDARDIZED, REBUILT, RowTrace, trace_row

runner = CliRunner()
CONTACTS = "crm/crm_contacts.csv"


def run(*arguments: str) -> tuple[int, str]:
    result = runner.invoke(app, list(arguments))
    return result.exit_code, result.output


@pytest.fixture
def url(test_database_url: str, monkeypatch: pytest.MonkeyPatch) -> Iterator[str]:
    monkeypatch.setenv("ONBOARDKIT_DATABASE_URL", test_database_url)
    migrate.upgrade(test_database_url)
    try:
        yield test_database_url
    finally:
        migrate.downgrade(test_database_url)


def every_row(url: str, firm: str) -> list[RowTrace]:
    engine = make_engine(url)
    try:
        with engine.connect() as connection:
            found = connection.exec_driver_sql(
                "select r.file, r.sheet, r.row_number from source_record r "
                f"join firm f on f.id = r.firm_id where f.name = '{firm}' order by r.id"
            ).all()
        return [trace_row(engine, firm, file, number, sheet) for file, sheet, number in found]
    finally:
        engine.dispose()


@pytest.mark.db
@pytest.mark.parametrize("preset", ["clean", "typical", "nightmare"])
def test_every_row_says_what_became_of_it(url: str, tmp_path: Path, preset: str) -> None:
    dataset = generate_dataset(resolve_config(preset, "sample", 9), tmp_path)
    assert run("ingest", str(dataset.path / "exports"), "--firm", "First")[0] == 0
    code, output = run("standardize", "1", "--firm", "First")
    assert code == 0, output
    traced = every_row(url, "First")
    assert any(r.sheet for r in traced)  # the advisor sheets
    for row in traced:
        where = (row.file, row.sheet, row.row_number)
        if row.role == "data":
            assert row.values and (row.reason or any(b.facts for b in row.became)), where
        else:
            assert row.role and not row.values, where
            # Only the report date line gives a fact without being data.
            facts = {fact for b in row.became for fact in b.facts}
            assert not facts or (row.role, facts) == ("preamble", {"as_of_date"}), where


@pytest.mark.db
def test_the_command_and_earlier_submissions(url: str, tmp_path: Path) -> None:
    dataset = generate_dataset(resolve_config("clean", "sample", 9), tmp_path)
    exports = dataset.path / "exports"
    assert run("ingest", str(exports), "--firm", "First")[0] == 0
    code, output = run("trace", "row", CONTACTS, "2", "--firm", "First")
    assert code == 0 and NOT_STANDARDIZED.format(1) in output
    assert run("standardize", "1", "--firm", "First")[0] == 0
    code, output = run("trace", "row", CONTACTS, "2", "--firm", "First")
    assert code == 0 and "became:" in output and "first_name" in output, output
    code, output = run("trace", "row", "custodian/custodian_accounts.csv", "4", "--firm", "First")
    assert code == 0 and "Owner 1: first " in output and "None" not in output, output
    code, output = run("trace", "row", CONTACTS, "1", "--firm", "First")
    assert code == 0 and "role: header" in output and "became:" not in output
    code, output = run("trace", "row", CONTACTS, "9999", "--firm", "First")
    assert code == 1 and "has no row 9999" in output
    code, output = run("trace", "row", "crm/none.csv", "1", "--firm", "First")
    assert code == 1 and "there is no file" in output
    code, output = run(
        "trace", "row", "book_of_business/book_of_business.xlsx", "1", "--firm", "First"
    )
    assert code == 1 and "give --sheet" in output, output

    # A second submission, one contact shorter, becomes the model.
    contacts = exports / "crm" / "crm_contacts.csv"
    lines = contacts.read_bytes().splitlines(keepends=True)
    contacts.write_bytes(b"".join(lines[:-1]))
    assert run("ingest", str(exports), "--firm", "First")[0] == 0
    assert run("standardize", "2", "--firm", "First")[0] == 0
    code, output = run("trace", "row", CONTACTS, "2", "--firm", "First", "--submission", "1")
    assert code == 0 and REBUILT in output and "clean values:" in output, output
    code, output = run("trace", "row", CONTACTS, "2", "--firm", "First")
    assert "(submission 2)" in output and "became:" in output
