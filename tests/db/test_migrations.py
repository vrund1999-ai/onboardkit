"""The migrations build the model in a real database, and the database enforces its rules."""

from collections.abc import Iterator
from decimal import Decimal
from typing import Any

import pytest
from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import CheckConstraint, Connection, Table, insert, inspect, select
from sqlalchemy.exc import IntegrityError
from typer.testing import CliRunner

from onboardkit.cli import app
from onboardkit.db import migrate
from onboardkit.db.engine import make_engine
from onboardkit.db.migrate import alembic_config
from onboardkit.model import tables as t

HEAD = str(ScriptDirectory.from_config(alembic_config()).get_current_head())
runner = CliRunner()


def table_names(url: str) -> set[str]:
    engine = make_engine(url)
    try:
        return set(inspect(engine).get_table_names()) - {"alembic_version"}
    finally:
        engine.dispose()


def differences(url: str) -> list[Any]:
    engine = make_engine(url)
    try:
        with engine.connect() as connection:
            return list(compare_metadata(MigrationContext.configure(connection), t.metadata))
    finally:
        engine.dispose()


@pytest.fixture
def empty_url(test_database_url: str) -> Iterator[str]:
    """The test database with no schema, emptied again afterwards."""
    migrate.downgrade(test_database_url)
    yield test_database_url
    migrate.downgrade(test_database_url)


@pytest.fixture
def migrated(empty_url: str, db_connection: Connection) -> Connection:
    # ``empty_url`` comes first so the rollback happens before the downgrade.
    migrate.upgrade(empty_url)
    return db_connection


def add(connection: Connection, table: Table, **values: Any) -> int:
    return int(
        connection.execute(insert(table).values(**values).returning(table.c.id)).scalar_one()
    )


def firm_with_account(connection: Connection, name: str) -> dict[str, int]:
    firm_id = add(connection, t.firm, name=name)
    return {
        "firm_id": firm_id,
        "source": add(
            connection, t.source_system, firm_id=firm_id, kind="custodian", name="Custodian"
        ),
        "account": add(connection, t.account, firm_id=firm_id, account_number="MC000001"),
        "security": add(connection, t.security, firm_id=firm_id, identifier="CASH"),
    }


def rejected(connection: Connection, table: Table, constraint: str, **values: Any) -> None:
    savepoint = connection.begin_nested()
    with pytest.raises(IntegrityError, match=constraint):
        connection.execute(insert(table).values(**values))
    savepoint.rollback()


@pytest.mark.db
def test_upgrade_creates_every_table_and_twice_changes_nothing(empty_url: str) -> None:
    assert table_names(empty_url) == set()
    assert migrate.current_revision(empty_url) is None
    migrate.upgrade(empty_url)
    assert table_names(empty_url) == set(t.metadata.tables)
    assert differences(empty_url) == [], "the migrations and model/tables.py disagree"
    migrate.upgrade(empty_url)
    assert migrate.current_revision(empty_url) == HEAD
    assert differences(empty_url) == []


@pytest.mark.db
def test_the_migrations_create_every_check_constraint(empty_url: str) -> None:
    migrate.upgrade(empty_url)
    engine = make_engine(empty_url)
    try:
        inspector = inspect(engine)
        for name, table in t.metadata.tables.items():
            declared = {str(c.name) for c in table.constraints if isinstance(c, CheckConstraint)}
            assert {str(c["name"]) for c in inspector.get_check_constraints(name)} == declared, name
    finally:
        engine.dispose()


@pytest.mark.db
def test_downgrade_and_upgrade_round_trip(empty_url: str) -> None:
    migrate.upgrade(empty_url)
    migrate.downgrade(empty_url)
    assert table_names(empty_url) == set()
    migrate.upgrade(empty_url)
    assert table_names(empty_url) == set(t.metadata.tables)


@pytest.mark.db
def test_one_firm_cannot_reference_another(migrated: Connection) -> None:
    ours = firm_with_account(migrated, "First Firm")
    theirs = firm_with_account(migrated, "Second Firm")
    common = {"firm_id": ours["firm_id"], "source_system_id": ours["source"]}
    rejected(
        migrated, t.balance, "fk_balance_firm_id_account_id", account_id=theirs["account"], **common
    )
    rejected(
        migrated,
        t.alias,
        "fk_alias_firm_id_account_id",
        account_id=theirs["account"],
        source_key="X",
        **common,
    )
    add(migrated, t.balance, account_id=ours["account"], amount=Decimal("10.25"), **common)
    assert migrated.execute(select(t.balance.c.amount)).scalar_one() == Decimal("10.25")


@pytest.mark.db
def test_the_database_refuses_orphans_duplicates_and_deletes(migrated: Connection) -> None:
    ours = firm_with_account(migrated, "First Firm")
    firm_id = ours["firm_id"]
    holding = {
        "firm_id": firm_id,
        "source_system_id": ours["source"],
        "security_id": ours["security"],
    }
    rejected(migrated, t.holding, "fk_holding_firm_id_account_id", account_id=999999, **holding)
    rejected(migrated, t.account, "uq_account", firm_id=firm_id, account_number="MC000001")
    rejected(
        migrated,
        t.alias,
        "ck_alias_one_target",
        firm_id=firm_id,
        source_system_id=ours["source"],
        source_key="nothing",
    )
    add(migrated, t.holding, account_id=ours["account"], **holding)
    savepoint = migrated.begin_nested()
    with pytest.raises(IntegrityError, match="fk_holding"):
        migrated.execute(t.account.delete().where(t.account.c.id == ours["account"]))
    savepoint.rollback()


@pytest.mark.db
def test_the_command_line_upgrades_and_reports(
    empty_url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ONBOARDKIT_DATABASE_URL", empty_url)
    before = runner.invoke(app, ["db", "current"])
    assert before.output.strip() == "no migrations applied"
    upgraded = runner.invoke(app, ["db", "upgrade"])
    assert (upgraded.exit_code, upgraded.output.strip()) == (0, f"database is at {HEAD}")
    assert runner.invoke(app, ["db", "current"]).output.strip() == HEAD


@pytest.mark.parametrize(
    ("url", "message"),
    [
        ("postgresql+psycopg://onboardkit:hunter2@localhost:1/x", "cannot use the database"),
        ("hunter2 is not a url", "is not a valid database URL"),
    ],
)
def test_the_command_line_explains_problems_without_the_password(
    url: str, message: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ONBOARDKIT_DATABASE_URL", url)
    result = runner.invoke(app, ["db", "upgrade"])
    assert result.exit_code == 1
    assert message in result.output
    assert "hunter2" not in result.output
