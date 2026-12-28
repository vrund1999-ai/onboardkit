"""Runs that change one firm's model wait for each other (E14-S1)."""

import threading
from collections.abc import Iterator
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import Engine, func, select

from onboardkit.db import migrate
from onboardkit.db.engine import make_engine
from onboardkit.ingest.submit import submit
from onboardkit.model import tables as t
from onboardkit.standardize import apply


@pytest.fixture
def engine(test_database_url: str) -> Iterator[Engine]:
    migrate.upgrade(test_database_url)
    opened = make_engine(test_database_url)
    try:
        yield opened
    finally:
        opened.dispose()
        migrate.downgrade(test_database_url)


def prepare(engine: Engine, folder: Path, firm: str, contacts: int) -> int:
    """Submit a firm's CRM files with ``contacts`` people, each with one account."""
    folder.mkdir()
    people = "".join(f"C{n},Ann,Lee{n},H{n}\n" for n in range(contacts))
    accounts = "".join(f"C{n},MC{n:06d},Roth IRA\n" for n in range(contacts))
    (folder / "crm_contacts.csv").write_text(
        "contact_id,first_name,last_name,household_id\n" + people
    )
    (folder / "crm_linked_accounts.csv").write_text(
        "contact_id,account_number,account_type\n" + accounts
    )
    return submit(engine, folder, firm)[0].id


def run_overlapping(
    engine: Engine, monkeypatch: pytest.MonkeyPatch, runs: list[tuple[str, int]]
) -> bool:
    """Standardize each (firm, submission) at once; whether all were inside a build together."""
    build = apply.build_model
    together = threading.Barrier(len(runs))
    failures: list[Exception] = []
    met: list[bool] = []

    def build_then_wait(*arguments: Any) -> Any:
        model = build(*arguments)
        try:
            together.wait(timeout=5)  # keep this transaction open until the others have built
            met.append(True)
        except threading.BrokenBarrierError:
            met.append(False)
        return model

    def run(firm: str, submission: int) -> None:
        try:
            apply.standardize(engine, firm, submission, date(2025, 12, 31))
        except Exception as error:  # reported by the assertion below
            failures.append(error)

    monkeypatch.setattr(apply, "build_model", build_then_wait)
    threads = [threading.Thread(target=run, args=arguments) for arguments in runs]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)
    assert not failures and len(met) == len(runs), failures
    return all(met)


def counts(engine: Engine) -> tuple[int, int, int]:
    with engine.connect() as connection:
        households, clients, accounts = (
            connection.execute(select(func.count()).select_from(table)).scalar_one()
            for table in (t.household, t.client, t.account)
        )
        return households, clients, accounts


@pytest.mark.db
def test_two_submissions_of_one_firm_never_store_the_model_twice(
    engine: Engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    first = prepare(engine, tmp_path / "a", "Firm", 3)
    second = prepare(engine, tmp_path / "b", "Firm", 2)
    assert not run_overlapping(engine, monkeypatch, [("Firm", first), ("Firm", second)])
    assert counts(engine) in ((3, 3, 3), (2, 2, 2))


@pytest.mark.db
def test_another_firm_does_not_wait(
    engine: Engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    one = prepare(engine, tmp_path / "a", "One", 3)
    two = prepare(engine, tmp_path / "b", "Two", 2)
    assert run_overlapping(engine, monkeypatch, [("One", one), ("Two", two)])
    assert counts(engine) == (5, 5, 5)
