"""Alembic environment: one linear history, applied over a connection to the configured URL."""

from __future__ import annotations

from alembic import context

from onboardkit.db.engine import make_engine
from onboardkit.db.settings import database_url
from onboardkit.model.tables import metadata

engine = make_engine(context.config.attributes.get("url") or database_url())
try:
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=metadata)
        with context.begin_transaction():
            context.run_migrations()
finally:
    engine.dispose()
