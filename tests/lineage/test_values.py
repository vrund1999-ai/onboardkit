"""Where values came from, asked through the command line."""

from collections.abc import Iterator

import pytest
from typer.testing import CliRunner

from onboardkit.cli import app
from onboardkit.datagen.pipeline import DatasetResult
from onboardkit.db import migrate
from onboardkit.db.engine import make_engine
from onboardkit.lineage.values import Trace, trace_value

runner = CliRunner()


def run(*arguments: str) -> tuple[int, str]:
    result = runner.invoke(app, list(arguments))
    return result.exit_code, result.output


@pytest.fixture
def url(
    test_database_url: str, clean_dataset: DatasetResult, monkeypatch: pytest.MonkeyPatch
) -> Iterator[str]:
    """Two firms holding the same exports, so every account number exists twice."""
    monkeypatch.setenv("ONBOARDKIT_DATABASE_URL", test_database_url)
    migrate.upgrade(test_database_url)
    try:
        for submission, firm in (("1", "First"), ("2", "Second")):
            assert run("ingest", str(clean_dataset.path / "exports"), "--firm", firm)[0] == 0
            assert run("standardize", submission, "--firm", firm)[0] == 0
        yield test_database_url
    finally:
        migrate.downgrade(test_database_url)


def rows(url: str, sql: str) -> list[tuple[object, ...]]:
    engine = make_engine(url)
    try:
        with engine.connect() as connection:
            return [tuple(row) for row in connection.exec_driver_sql(sql)]
    finally:
        engine.dispose()


def trace(url: str, firm: str, kind: str, key: str) -> Trace:
    engine = make_engine(url)
    try:
        return trace_value(engine, firm, kind, key)
    finally:
        engine.dispose()


@pytest.mark.db
def test_every_origin_of_an_account_is_listed_and_any_spelling_finds_it(url: str) -> None:
    # A custodian account that the CRM also lists, with a balance and holdings.
    number, account = rows(
        url,
        "select a.account_number, a.id from account a join firm f on f.id = a.firm_id "
        "where f.name = 'First' and exists (select 1 from holding h where h.account_id = a.id) "
        "and exists (select 1 from account_owner o where o.account_id = a.id) "
        "order by a.id limit 1",
    )[0]
    found = trace(url, "First", "account", str(number))
    stored = rows(
        url,
        f"select count(*) from value_origin where account_id = {account} "
        f"or balance_id in (select id from balance where account_id = {account}) "
        f"or holding_id in (select id from holding where account_id = {account})",
    )
    assert len(found.origins) == stored[0][0]
    subjects = {o.subject.split()[0] for o in found.origins}
    assert subjects == {"account", "balance", "holding"}
    links = [o for o in found.origins if o.fact == "account"]
    assert links and all(o.column in ("Acct #", "AcctNo") for o in links), links
    others = [o for o in found.origins if not o.chosen]
    assert others and all(o.source != "custodian" for o in others)
    spellings = {o.original for o in found.origins if o.fact == "account_number"}
    spellings |= {str(number).lower(), f" {str(number)[:2]}-{str(number)[2:]} "}
    for spelling in spellings:
        assert trace(url, "First", "account", spelling).origins == found.origins, spelling


@pytest.mark.db
def test_clients_households_and_securities_are_found_by_their_keys(url: str) -> None:
    for kind, fact in (("client", "last_name"), ("household", "name"), ("security", "identifier")):
        key = rows(
            url,
            f"select al.source_key from alias al join firm f on f.id = al.firm_id "
            f"where f.name = 'First' and al.{kind}_id is not null order by al.id limit 1",
        )[0][0]
        found = trace(url, "First", kind, str(key).lower())
        assert fact in {o.fact for o in found.origins}, kind


@pytest.mark.db
def test_the_command_narrows_to_a_fact_and_keeps_firms_apart(url: str) -> None:
    number = str(
        rows(
            url,
            "select account_number from account a join firm f on f.id = a.firm_id "
            "where f.name = 'First' order by a.id limit 1",
        )[0][0]
    )
    code, output = run("trace", "value", "account", number, "--firm", "First", "--fact", "type")
    assert code == 0, output
    assert "type: " in output and "account_number" not in output
    assert "column Acct Type" in output
    code, output = run("trace", "value", "account", number, "--firm", "First", "--fact", "nope")
    assert code == 1 and "the facts are" in output
    code, output = run("trace", "value", "account", "MC000000", "--firm", "First")
    assert code == 1 and "has no account known as" in output
    # A third firm with no accounts does not see the other firms' numbers.
    engine = make_engine(url)
    with engine.begin() as connection:
        connection.exec_driver_sql("insert into firm (name) values ('Empty')")
    engine.dispose()
    code, output = run("trace", "value", "account", number, "--firm", "Empty")
    assert code == 1 and "has no account known as" in output
