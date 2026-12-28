"""The model built from a submission, compared with the truth."""

import csv
import json
from collections import Counter
from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import Connection, func, select
from typer.testing import CliRunner

from onboardkit.cli import app
from onboardkit.datagen.config import resolve_config
from onboardkit.datagen.pipeline import DatasetResult, generate_dataset
from onboardkit.db import migrate
from onboardkit.db.engine import make_engine
from onboardkit.ingest.read import read_file
from onboardkit.ingest.records import DataRow
from onboardkit.model import tables as t
from onboardkit.standardize.build import MODEL_TABLES, _cells

runner = CliRunner()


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


@pytest.fixture
def connection(url: str) -> Iterator[Connection]:
    engine = make_engine(url)
    try:
        with engine.connect() as opened:
            yield opened
    finally:
        engine.dispose()


def load(dataset: DatasetResult, firm: str, submission: str) -> str:
    assert run("ingest", str(dataset.path / "exports"), "--firm", firm)[0] == 0
    code, output = run("standardize", submission, "--firm", firm)
    assert code == 0, output
    return output


def rows(connection: Connection, sql: str) -> list[Any]:
    return list(connection.exec_driver_sql(sql))


def check_cells(connection: Connection, exports: Path) -> None:
    """Every origin's text is in the cell it names, reading the exported files themselves."""
    origins = rows(
        connection,
        "select r.file, r.sheet, r.row_number, o.column_name, o.original_value, o.fact "
        "from value_origin o join source_record r on r.id = o.source_record_id",
    )
    connection.rollback()
    assert origins
    files: dict[str, dict[str | None, dict[int, list[str]]]] = {}
    for path, sheet, number, column, original, fact in origins:
        if path not in files:
            files[path] = {}
            for row in read_file(exports / path).rows:
                files[path].setdefault(row.sheet, {})[row.number] = row.cells
        lines = files[path][sheet]
        cells = lines[number]
        where = (path, sheet, number, column, original)
        if column is None:  # the report date line above the header
            assert fact == "as_of_date" and any(original in cell for cell in cells), where
            continue
        header = next(
            names
            for line in range(number - 1, 0, -1)
            if column in (names := [cell.strip() for cell in lines.get(line, [])])
        )
        index = max(i for i, name in enumerate(header) if name == column)
        assert cells[index] == original, where


def test_a_filled_down_value_is_traced_to_the_row_that_states_it() -> None:
    row = DataRow(12, None, 7, {"Household": "Lee", "AcctNo": "A1"}, {"Household": 5})
    results = {name: {"value": text} for name, text in row.values.items()}
    cells = _cells(row, results, {5: 10, 7: 12})
    assert (cells["Household"].record_id, cells["Household"].column) == (10, "Household")
    assert cells["AcctNo"].record_id == 12


@pytest.mark.db
def test_the_origins_of_one_entity_are_found_by_an_index(
    connection: Connection, clean_dataset: DatasetResult
) -> None:
    load(clean_dataset, "First", "1")
    connection.exec_driver_sql("set enable_seqscan = off")  # the sample tables are tiny
    for column in ("household_id", "client_id", "account_id", "source_record_id"):
        plan = rows(
            connection,
            f"explain select * from value_origin where firm_id = 1 and {column} = 1",
        )
        assert f"ix_value_origin_firm_id_{column}" in str(plan), plan
    connection.rollback()


def snapshot(connection: Connection) -> dict[str, list[Any]]:
    """Every model entity as its facts, without ids."""
    queries = {
        "households": "select name, advisor from household",
        "clients": "select first_name, last_name, date_of_birth, household_role from client",
        "accounts": "select account_number, type, status, open_date from account",
        "owners": "select account_number, last_name, first_name from account_owner "
        "join account on account.id = account_id join client on client.id = client_id",
        "balances": "select account_number, kind, amount, as_of_date from balance "
        "join account on account.id = account_id "
        "join source_system s on s.id = source_system_id",
        "holdings": "select account_number, identifier, quantity, value from holding "
        "join account on account.id = account_id "
        "join security on security.id = security_id",
    }
    found = {
        name: sorted(map(tuple, rows(connection, sql)), key=str) for name, sql in queries.items()
    }
    connection.rollback()
    return found


@pytest.mark.db
def test_the_clean_model_matches_the_truth(
    connection: Connection, clean_dataset: DatasetResult
) -> None:
    load(clean_dataset, "First", "1")
    truth = json.loads((clean_dataset.path / "truth" / "firm.json").read_text(encoding="utf-8"))
    with (clean_dataset.path / "truth" / "entities_not_exported.csv").open(encoding="utf-8") as f:
        absent = {r["truth_id"] for r in csv.DictReader(f)}
    accounts = {a["account_id"]: a for a in truth["accounts"] if a["account_id"] not in absent}
    model = snapshot(connection)
    assert {a[0] for a in model["accounts"]} == {a["account_number"] for a in accounts.values()}
    custodian = {a[0]: a[2] for a in model["balances"] if a[1] == "custodian"}
    assert custodian == {a["account_number"]: Decimal(a["balance"]) for a in accounts.values()}
    people = Counter(
        (p["first_name"], p["last_name"], p["date_of_birth"])
        for p in truth["people"]
        if p["person_id"] not in absent
    )
    assert Counter((c[0], c[1], str(c[2])) for c in model["clients"]) == people
    symbols = {s["security_id"]: s["symbol"] for s in truth["securities"]}
    assert {(h[0], h[1], h[2], h[3]) for h in model["holdings"]} == {
        (
            accounts[h["account_id"]]["account_number"],
            symbols[h["security_id"]],
            Decimal(h["quantity"]),
            Decimal(h["value"]),
        )
        for h in truth["holdings"]
        if h["account_id"] in accounts
    }


@pytest.mark.db
@pytest.mark.parametrize("preset", ["clean", "typical", "nightmare"])
def test_every_fact_has_an_origin_and_building_again_changes_nothing(
    url: str, connection: Connection, tmp_path: Path, preset: str
) -> None:
    dataset = generate_dataset(resolve_config(preset, "sample", 9), tmp_path)
    assert "model: " in load(dataset, "First", "1")
    check_cells(connection, dataset.path / "exports")
    # Each non-null fact column, and each link, has an origin row of the same entity and fact.
    for table in ("household", "client", "account", "security", "balance", "holding"):
        columns = [c.name for c in t.metadata.tables[table].columns]
        for column in columns:
            if column in ("id", "firm_id", "source_system_id"):
                continue
            fact = column.removesuffix("_id")
            missing = rows(
                connection,
                f"select count(*) from {table} e where e.{column} is not null and not exists "
                f"(select 1 from value_origin o where o.{table}_id = e.id and o.fact = '{fact}')",
            )
            assert missing[0][0] == 0, (table, column)
    unowned = rows(
        connection,
        "select count(*) from account_owner a where not exists (select 1 from value_origin o "
        "where o.account_id = a.account_id and o.fact = 'owners')",
    )
    assert unowned[0][0] == 0
    one_balance = rows(
        connection,
        "select count(*) from (select account_id, source_system_id from balance "
        "group by 1, 2 having count(*) > 1) x",
    )
    assert one_balance[0][0] == 0
    before = snapshot(connection)
    assert run("standardize", "1", "--firm", "First")[0] == 0
    assert snapshot(connection) == before


@pytest.mark.db
def test_building_one_firm_leaves_the_other_alone(
    connection: Connection, sample_dataset: DatasetResult
) -> None:
    load(sample_dataset, "First", "1")
    load(sample_dataset, "Second", "2")

    def ids(firm: str) -> list[int]:
        firm_id = connection.execute(select(t.firm.c.id).where(t.firm.c.name == firm)).scalar_one()
        found = [
            connection.execute(
                select(func.coalesce(func.sum(table.c.id), 0)).where(table.c.firm_id == firm_id)
            ).scalar_one()
            for table in MODEL_TABLES
            if "id" in table.c
        ]
        connection.rollback()
        return found

    first = ids("First")
    assert run("standardize", "2", "--firm", "Second")[0] == 0
    assert ids("First") == first
