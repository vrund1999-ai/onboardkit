"""The ``onboardkit`` command line. It only parses arguments and prints; logic lives in packages."""

from __future__ import annotations

from collections.abc import Callable

import typer
from sqlalchemy.exc import ArgumentError, OperationalError

from onboardkit.db import migrate
from onboardkit.db.settings import DATABASE_URL_VARIABLE, database_url, safe_url

app = typer.Typer(no_args_is_help=True, help="Onboard an advisor firm's exports.")
db_app = typer.Typer(no_args_is_help=True, help="Manage the database schema.")
app.add_typer(db_app, name="db")


def _with_database(action: Callable[[str], None]) -> None:
    """Run ``action`` with the configured URL, reporting problems without ever showing secrets."""
    url = database_url()
    try:
        shown = safe_url(url)
    except ArgumentError:
        typer.echo(f"error: {DATABASE_URL_VARIABLE} is not a valid database URL", err=True)
        raise typer.Exit(1) from None
    try:
        action(url)
    except OperationalError as error:
        reason = str(error.orig).splitlines()[0]
        typer.echo(f"error: cannot use the database {shown}: {reason}", err=True)
        raise typer.Exit(1) from None


@db_app.command()
def upgrade() -> None:
    """Bring the database to the latest schema version."""

    def run(url: str) -> None:
        migrate.upgrade(url)
        typer.echo(f"database is at {migrate.current_revision(url)}")

    _with_database(run)


@db_app.command()
def current() -> None:
    """Print the schema version the database is at."""

    def run(url: str) -> None:
        typer.echo(migrate.current_revision(url) or "no migrations applied")

    _with_database(run)
