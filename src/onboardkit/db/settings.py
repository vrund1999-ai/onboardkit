"""Where the database is, read from the environment."""

from __future__ import annotations

import os
from collections.abc import Mapping

from sqlalchemy.engine import make_url

DATABASE_URL_VARIABLE = "ONBOARDKIT_DATABASE_URL"
# The database that ``docker compose up -d db`` starts (see compose.yaml).
LOCAL_DATABASE_URL = "postgresql+psycopg://onboardkit:onboardkit@localhost:5432/onboardkit"


def database_url(environ: Mapping[str, str] | None = None) -> str:
    """``ONBOARDKIT_DATABASE_URL`` when set and not empty, otherwise the local default."""
    values = os.environ if environ is None else environ
    return values.get(DATABASE_URL_VARIABLE) or LOCAL_DATABASE_URL


def safe_url(url: str) -> str:
    """``url`` with the password masked: the only form that may be logged or shown."""
    return make_url(url).render_as_string(hide_password=True)
