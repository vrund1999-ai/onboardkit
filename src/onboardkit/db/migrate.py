"""Bring a database's schema up to date, using the migrations shipped with the package."""

from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory

from onboardkit.db.engine import make_engine
from onboardkit.db.settings import database_url

MIGRATIONS = Path(__file__).with_name("migrations")


class MigrationStoppedError(Exception):
    """A migration that cannot go on; the message says what to do."""


def alembic_config(url: str | None = None) -> Config:
    """The Alembic configuration, built in code so no ``alembic.ini`` is needed."""
    config = Config()
    config.set_main_option("script_location", MIGRATIONS.as_posix())
    # Passed outside the ini options, which would treat a "%" in a password as interpolation.
    config.attributes["url"] = url or database_url()
    return config


def upgrade(url: str | None = None, revision: str = "head") -> None:
    command.upgrade(alembic_config(url), revision)


def downgrade(url: str | None = None, revision: str = "base") -> None:
    command.downgrade(alembic_config(url), revision)


def head_revision() -> str | None:
    """The newest revision shipped with the package."""
    return ScriptDirectory.from_config(alembic_config()).get_current_head()


def current_revision(url: str | None = None) -> str | None:
    """The revision the database is at, or None when no migration has been applied."""
    engine = make_engine(url)
    try:
        with engine.connect() as connection:
            return MigrationContext.configure(connection).get_current_revision()
    finally:
        engine.dispose()
