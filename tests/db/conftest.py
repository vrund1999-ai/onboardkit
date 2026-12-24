"""Fixtures for tests marked ``db``: one throwaway database per session, rolled back per test."""

from __future__ import annotations

import os
import secrets
from collections.abc import Iterator

import pytest
from sqlalchemy import Connection, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import OperationalError

from onboardkit.db.engine import make_engine
from onboardkit.db.settings import database_url, safe_url
from tests.db.support import TEST_DATABASE_PREFIX, database_unavailable, require_test_database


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
                transaction.rollback()
    finally:
        engine.dispose()
