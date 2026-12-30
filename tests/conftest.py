"""Shared fixtures. See docs/testing.md for the test levels and markers."""

from __future__ import annotations

import os
import secrets
from collections.abc import Iterator
from pathlib import Path

import anthropic
import pytest
from sqlalchemy import Connection, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import OperationalError

from onboardkit.datagen.config import resolve_config
from onboardkit.datagen.pipeline import DatasetResult, generate_dataset
from onboardkit.db import migrate
from onboardkit.db.engine import make_engine
from onboardkit.db.settings import database_url, safe_url
from tests.db.support import TEST_DATABASE_PREFIX, database_unavailable, require_test_database

REPO_ROOT = Path(__file__).resolve().parents[1]
GENERATED = REPO_ROOT / "data" / "generated"


def snapshot(root: Path) -> list[str] | None:
    """The sorted names directly under ``root``, or None when it does not exist."""
    if not root.is_dir():
        return None
    return sorted(p.name for p in root.iterdir())


@pytest.fixture(scope="session")
def sample_dataset(tmp_path_factory: pytest.TempPathFactory) -> DatasetResult:
    """The ``typical`` preset at ``sample`` size, seed 42, generated once per test session."""
    return generate_dataset(
        resolve_config("typical", "sample", 42), tmp_path_factory.mktemp("sample_dataset")
    )


@pytest.fixture(scope="session")
def clean_dataset(tmp_path_factory: pytest.TempPathFactory) -> DatasetResult:
    """The ``clean`` preset at ``sample`` size, seed 42, generated once per test session."""
    return generate_dataset(
        resolve_config("clean", "sample", 42), tmp_path_factory.mktemp("clean_dataset")
    )


@pytest.fixture
def tmp_out_root(tmp_path: Path) -> Path:
    """An empty output root for tests that generate their own datasets."""
    return tmp_path / "out"


# The SDK's own client, for the one test that shows what happens without a credential.
REAL_CLIENT = anthropic.Anthropic


@pytest.fixture(autouse=True)
def never_call_the_ai_service(monkeypatch: pytest.MonkeyPatch) -> None:
    """Tests answer from recordings (E18-S3); opening a live client fails the test."""

    def refuse(*_: object, **__: object) -> None:
        raise AssertionError("a test tried to open a live client of the AI service")

    monkeypatch.setenv("ONBOARDKIT_AI", "replay")
    monkeypatch.setattr(anthropic, "Anthropic", refuse)


@pytest.fixture(autouse=True)
def never_touch_repository_data() -> Iterator[None]:
    """Fail any test that creates or removes anything under the repository's data/generated."""
    before = snapshot(GENERATED)
    yield
    after = snapshot(GENERATED)
    assert after == before, f"a test changed {GENERATED}: {before} -> {after}"


# Database fixtures, for tests marked ``db``: one throwaway database per session.


@pytest.fixture(scope="session")
def test_database_url() -> Iterator[str]:
    """Create ``onboardkit_test_<random>`` on the configured server and drop it afterwards."""
    server = make_url(database_url())
    name = f"{TEST_DATABASE_PREFIX}{secrets.token_hex(6)}"
    # Databases are created from the server's maintenance database, never the developer's own.
    admin_url = server.set(database="postgres").render_as_string(hide_password=False)
    admin = make_engine(admin_url, isolation_level="AUTOCOMMIT")
    try:
        try:
            with admin.connect() as connection:
                connection.execute(text(f'CREATE DATABASE "{name}"'))
        except OperationalError as error:
            reason = f"{safe_url(admin_url)}: {str(error.orig).splitlines()[0]}"
            database_unavailable(reason, os.environ)
        try:
            url = server.set(database=name).render_as_string(hide_password=False)
            yield require_test_database(url)
        finally:
            with admin.connect() as connection:
                connection.execute(text(f'DROP DATABASE "{name}" WITH (FORCE)'))
    finally:
        admin.dispose()


@pytest.fixture
def db_connection(test_database_url: str) -> Iterator[Connection]:
    """A connection to the test database inside a transaction that is rolled back afterwards."""
    engine = make_engine(require_test_database(test_database_url))
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                yield connection
            finally:
                if transaction.is_active:
                    transaction.rollback()
    finally:
        engine.dispose()


@pytest.fixture
def database(test_database_url: str, db_connection: Connection) -> Iterator[Connection]:
    """``db_connection`` with the current schema; the test database is emptied again afterwards."""
    migrate.upgrade(test_database_url)
    try:
        yield db_connection
    finally:
        db_connection.rollback()
        migrate.downgrade(test_database_url)
