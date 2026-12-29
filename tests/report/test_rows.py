"""Every row of every file is accounted for (E15-S1)."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy import Engine, func, select
from typer.testing import CliRunner

from onboardkit.cli import app
from onboardkit.datagen.config import resolve_config
from onboardkit.datagen.pipeline import generate_dataset
from onboardkit.db import migrate
from onboardkit.db.engine import make_engine
from onboardkit.ingest.files import SubmissionError
from onboardkit.ingest.submit import submit
from onboardkit.lineage.rows import trace_row
from onboardkit.model import tables as t
from onboardkit.report.rows import NOT_DATA, NOT_USED, USED, by_source, counts, report_rows
from onboardkit.standardize.apply import standardize

FIRM = "First"
runner = CliRunner()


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


def exports(folder: Path, preset: str = "clean") -> Path:
    return generate_dataset(resolve_config(preset, 5, 9), folder).path / "exports"


def run(*arguments: str) -> tuple[int, str]:
    result = runner.invoke(app, list(arguments))
    return result.exit_code, result.output


@pytest.mark.db
@pytest.mark.parametrize("preset", ["clean", "typical", "nightmare"])
def test_the_categories_add_up_to_the_rows_read(
    engine: Engine, tmp_path: Path, preset: str
) -> None:
    number = submit(engine, exports(tmp_path, preset), FIRM)[0].id
    standardize(engine, FIRM, number)
    report = report_rows(engine, FIRM, number)

    r, f = t.source_record.c, t.submission_file.c
    with engine.connect() as connection:
        found = connection.execute(
            select(f.path, func.count(r.id))
            .select_from(t.submission_file.outerjoin(t.source_record, r.submission_file_id == f.id))
            .group_by(f.path)
        )
        stored = {path: count for path, count in found}
    assert {a.path: sum(len(c.rows) for c in counts(a.rows)) for a in report.files} == stored
    assert sum(sum(by.values()) for _, _, by in by_source(report.files)) == sum(stored.values())

    for file in report.files:
        for row in file.rows:
            assert (row.reason is not None) == (row.category in (NOT_USED, NOT_DATA)), row
            if row.category != NOT_DATA:  # the report and `trace row` agree
                trace = trace_row(engine, FIRM, file.path, row.row_number, row.sheet)
                assert (trace.reason is None) == (row.category == USED), (file.path, row)


@pytest.mark.db
def test_a_file_that_was_not_loaded_says_why(engine: Engine, tmp_path: Path) -> None:
    folder = exports(tmp_path)
    (folder / "notes.csv").write_text("colour,shape\nred,round\n", encoding="utf-8")
    assert run("ingest", str(folder), "--firm", FIRM)[0] == 3
    assert run("standardize", "1", "--firm", FIRM)[0] == 3
    code, output = run("report", "1", "--firm", FIRM)
    assert code == 0 and "notes.csv: not loaded, unrecognized: " in output, output
    assert "unknown source: 1 file, 0 rows read" in output
    code, output = run("report", "1", "--firm", FIRM, "--rows")
    assert code == 0 and "rows 1\n" in output and "[" in output, output


@pytest.mark.db
def test_only_the_submission_the_model_was_built_from(engine: Engine, tmp_path: Path) -> None:
    folder = exports(tmp_path)
    assert run("ingest", str(folder), "--firm", FIRM)[0] == 0
    code, output = run("report", "1", "--firm", FIRM)
    assert code == 1 and "has not been standardized" in output, output
    assert run("standardize", "1", "--firm", FIRM)[0] == 0
    assert run("report", "1", "--firm", FIRM)[0] == 0

    # A later submission whose rows give the model nothing still replaces it.
    other = tmp_path / "other"
    other.mkdir()
    (other / "crm_linked_accounts.csv").write_text(
        "contact_id,account_number,account_type\n", encoding="utf-8"
    )
    assert run("ingest", str(other), "--firm", FIRM)[0] == 0
    assert run("standardize", "2", "--firm", FIRM, "--as-of", "2025-12-31")[0] == 0
    with pytest.raises(SubmissionError, match="rebuilt from another submission"):
        report_rows(engine, FIRM, 1)
    assert run("report", "2", "--firm", FIRM)[0] == 0
    code, output = run("trace", "row", "crm/crm_contacts.csv", "2", "--firm", FIRM)
    assert code == 0 and "rebuilt from another submission" in output, output


@pytest.mark.db
def test_an_upgrade_remembers_what_the_model_was_built_from(
    engine: Engine, test_database_url: str, tmp_path: Path
) -> None:
    number = submit(engine, exports(tmp_path), FIRM)[0].id
    standardize(engine, FIRM, number)
    engine.dispose()
    migrate.downgrade(test_database_url, "0011_firm_names")
    migrate.upgrade(test_database_url)
    assert report_rows(engine, FIRM, number).files
