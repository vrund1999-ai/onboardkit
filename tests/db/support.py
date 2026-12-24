"""The safety rules of the database tests, kept apart from the fixtures so they can be tested."""

from __future__ import annotations

from collections.abc import Mapping
from typing import NoReturn

import pytest
from sqlalchemy.engine import make_url

from onboardkit.db.settings import safe_url

TEST_DATABASE_PREFIX = "onboardkit_test_"


def require_test_database(url: str) -> str:
    """Return ``url`` only if it names a throwaway test database; refuse anything else."""
    name = make_url(url).database or ""
    if not name.startswith(TEST_DATABASE_PREFIX):
        raise RuntimeError(
            f"refusing to run tests against {safe_url(url)}: "
            f"the database name must start with {TEST_DATABASE_PREFIX!r}"
        )
    return url


def database_unavailable(reason: str, environ: Mapping[str, str]) -> NoReturn:
    """Skip on a developer's machine, but fail in CI so a missing database cannot hide."""
    if environ.get("CI") == "true":
        pytest.fail(f"no database server in CI: {reason}", pytrace=False)
    pytest.skip(f"no database server (start one with `docker compose up -d db`): {reason}")
