"""One name, one firm, however it is typed."""

from collections.abc import Iterator

import pytest
from typer.testing import CliRunner

from onboardkit.cli import app
from onboardkit.datagen.pipeline import DatasetResult
from onboardkit.db import migrate
from onboardkit.db.engine import make_engine

runner = CliRunner()
FIRST = "Example Wealth"
TYPED = "  example   WEALTH "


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


def execute(url: str, sql: str) -> None:
    engine = make_engine(url)
    try:
        with engine.begin() as connection:
            connection.exec_driver_sql(sql)
    finally:
        engine.dispose()


@pytest.mark.db
def test_any_spelling_reaches_the_firm_in_every_command(
    url: str, clean_dataset: DatasetResult
) -> None:
    exports = str(clean_dataset.path / "exports")
    code, output = run("ingest", exports, "--firm", FIRST)
    assert code == 0 and f"new firm: {FIRST}" in output, output
    code, output = run("ingest", exports, "--firm", TYPED)
    assert code == 0 and f"already exists for {FIRST};" in output, output
    assert "new firm" not in output
    number = "1"
    for command in (
        ("standardize", number),
        ("submissions", "list"),
        ("submissions", "show", number),
        ("trace", "row", "crm/crm_contacts.csv", "2"),
    ):
        code, output = run(*command, "--firm", TYPED)
        assert code == 0, (command, output)
    assert f"for {FIRST}" in run("submissions", "show", number, "--firm", TYPED)[1]
    code, output = run("trace", "value", "security", "CASH", "--firm", TYPED)
    assert code == 0, output
    execute(url, "insert into firm (name) values ('Another Firm')")
    code, output = run("firms", "list")
    assert (code, output.splitlines()) == (
        0,
        ["Another Firm: 0 submissions", f"{FIRST}: 1 submission"],
    )


@pytest.mark.db
def test_the_upgrade_stops_at_names_that_collide_and_merges_nothing(url: str) -> None:
    migrate.downgrade(url, "0010_unused_reason")
    execute(url, f"insert into firm (name) values ('{FIRST}'), ('example  wealth'), ('Other')")
    code, output = run("db", "upgrade")
    assert code == 1, output
    assert f"'{FIRST}', 'example  wealth'" in output and "Other" not in output
    assert migrate.current_revision(url) == "0010_unused_reason"
    execute(url, "update firm set name = 'Example Two' where name = 'example  wealth'")
    assert run("db", "upgrade")[0] == 0
