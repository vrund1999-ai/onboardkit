"""Create the SQLAlchemy engine."""

from __future__ import annotations

from typing import Any

from sqlalchemy import Engine, create_engine

from onboardkit.db.settings import database_url

CONNECT_TIMEOUT_SECONDS = 5


def make_engine(url: str | None = None, **options: Any) -> Engine:
    """An engine for ``url``, or for the configured database. Nothing connects until first use."""
    options.setdefault("connect_args", {"connect_timeout": CONNECT_TIMEOUT_SECONDS})
    return create_engine(url or database_url(), **options)
