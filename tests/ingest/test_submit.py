"""The ``onboardkit ingest`` and ``submissions`` commands, against a real database."""

import shutil
from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy import func, select
from typer.testing import CliRunner

from onboardkit.cli import app
from onboardkit.datagen.pipeline import DatasetResult
from onboardkit.db import migrate
from onboardkit.db.engine import make_engine
from onboardkit.model import tables as t

runner = CliRunner()


@pytest.fixture
def url(test_database_url: str, monkeypatch: pytest.MonkeyPatch) -> Iterator[str]:
    monkeypatch.setenv("ONBOARDKIT_DATABASE_URL", test_database_url)
    migrate.upgrade(test_database_url)
    try:
        yield test_database_url
    finally:
        migrate.downgrade(test_database_url)


@pytest.fixture
def exports(sample_dataset: DatasetResult, tmp_path: Path) -> Path:
    target = tmp_path / "exports"
    shutil.copytree(sample_dataset.path / "exports", target)
    return target


def run(*arguments: str) -> tuple[int, str]:
    result = runner.invoke(app, list(arguments))
    return result.exit_code, result.output


def counts(url: str) -> tuple[int, int, int]:
    engine = make_engine(url)
    try:
        with engine.connect() as connection:
            firms, submissions, records = (
                connection.execute(select(func.count()).select_from(table)).scalar_one()
                for table in (t.firm, t.submission, t.source_record)
            )
            return firms, submissions, records
    finally:
        engine.dispose()


@pytest.mark.db
def test_a_submission_accounts_for_every_file_and_repeats_safely(url: str, exports: Path) -> None:
    code, output = run("ingest", str(exports), "--firm", "First")
    assert code == 0, output
    for path in exports.rglob("*.*"):
        assert path.relative_to(exports).as_posix() in output
    assert "5 files, 5 loaded" in output
    assert "preamble 2, header 1, data 43, trailer 1" in output  # the account master
    assert "ignored" in output
    before = counts(url)
    code, again = run("ingest", str(exports), "--firm", " First ")
    assert code == 0 and "already exists for First; nothing was changed" in again
    assert counts(url) == before


@pytest.mark.db
def test_a_bad_file_is_reported_and_the_rest_loads(url: str, exports: Path) -> None:
    (exports / "latin.csv").write_bytes(b"name\n\x81\x8d\n")
    (exports / "other.csv").write_text("a,b\n", encoding="utf-8")
    code, output = run("ingest", str(exports), "--firm", "First")
    assert code == 3, output
    assert "Windows-1252 text" in output and "no known header" in output
    assert "7 files, 5 loaded" in output
    assert run("ingest", str(exports), "--firm", "First")[0] == 3
    code, stated = run("ingest", str(exports), "--firm", "First", "--source", "other.csv=crm")
    assert code == 3 and "7 files, 6 loaded" in stated
    assert counts(url)[1] == 2  # a different statement is a different submission


@pytest.mark.db
def test_two_firms_see_only_their_own_submissions(url: str, exports: Path) -> None:
    run("ingest", str(exports), "--firm", "First")
    run("ingest", str(exports), "--firm", "Second")
    firms, submissions, records = counts(url)
    assert (firms, submissions) == (2, 2) and records % 2 == 0
    first = run("submissions", "list", "--firm", "First")[1].splitlines()
    second = run("submissions", "list", "--firm", "Second")[1].splitlines()
    assert len(first) == len(second) == 1 and first != second
    other_id = second[0].split()[1].rstrip(":")
    code, output = run("submissions", "show", other_id, "--firm", "First")
    assert (code, output.strip()) == (1, f"error: firm 'First' has no submission {other_id}")
    code, shown = run("submissions", "show", other_id, "--firm", "Second")
    assert code == 0 and "5 files, 5 loaded" in shown


@pytest.mark.db
def test_mistakes_are_explained_and_write_nothing(url: str, exports: Path) -> None:
    for arguments, message in [
        (["ingest", str(exports / "absent"), "--firm", "First"], "is not a folder"),
        (["ingest", str(exports), "--firm", " "], "firm name is empty"),
        (["ingest", str(exports), "--firm", "First", "--source", "crm"], "PATH=KIND"),
        (["submissions", "list", "--firm", "Nobody"], "no firm named 'Nobody'"),
    ]:
        code, output = run(*arguments)
        assert code == 1 and message in output, output
    assert counts(url) == (0, 0, 0)


@pytest.mark.db
def test_an_old_database_says_how_to_update_it(
    test_database_url: str, exports: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ONBOARDKIT_DATABASE_URL", test_database_url)
    code, output = run("ingest", str(exports), "--firm", "First")
    assert code == 1 and "onboardkit db upgrade" in output


def test_a_missing_firm_option_is_a_usage_error() -> None:
    assert run("ingest", ".")[0] == 2


@pytest.mark.db
def test_a_file_with_no_recognized_layout_is_loaded_unclassified(url: str, exports: Path) -> None:
    (exports / "other.csv").write_text("a,b\n1,2\n", encoding="utf-8")
    code, output = run("ingest", str(exports), "--firm", "First", "--source", "other.csv=crm")
    assert code == 0 and "rows not classified: no recognized layout" in output


@pytest.mark.db
def test_a_windows_1252_file_loads_and_says_so(url: str, tmp_path: Path) -> None:
    folder = tmp_path / "in"
    folder.mkdir()
    (folder / "c.csv").write_bytes("contact_id,first_name,last_name\n1,Zoë,N\n".encode("cp1252"))
    code, output = run("ingest", str(folder), "--firm", "First")
    assert code == 0 and "read as Windows-1252" in output, output
    assert "read as Windows-1252" in run("submissions", "show", "1", "--firm", "First")[1]
