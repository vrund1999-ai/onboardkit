"""Score the fixed datasets and record the result, with the page that shows it.

Run this only after the scores changed on purpose. It needs the database server
(``docker compose up -d --wait db``) and works in a database of its own, which it drops.
Usage: python scripts/update_expected_scores.py
"""

from __future__ import annotations

import json
import secrets
import tempfile
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.engine import make_url

from onboardkit.datagen import GENERATOR_VERSION
from onboardkit.db import migrate
from onboardkit.db.engine import make_engine
from onboardkit.db.settings import database_url
from onboardkit.evaluate.record import SCORED_DATASETS, Score, measure, page

ROOT = Path(__file__).resolve().parents[1]
EXPECTED = ROOT / "tests/evaluate/expected/scores.json"
PAGE = ROOT / "docs/scores.md"


def _score_all() -> dict[str, Score]:
    server = make_url(database_url())
    name = f"onboardkit_score_{secrets.token_hex(6)}"
    admin_url = server.set(database="postgres").render_as_string(hide_password=False)
    admin = make_engine(admin_url, isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        connection.execute(text(f'CREATE DATABASE "{name}"'))
    try:
        url = server.set(database=name).render_as_string(hide_password=False)
        migrate.upgrade(url)
        engine = make_engine(url)
        try:
            with tempfile.TemporaryDirectory() as tmp:
                scores = {}
                for dataset in SCORED_DATASETS:
                    scores[dataset] = measure(engine, dataset, Path(tmp))
                    print(f"{dataset}: {scores[dataset]['values']}")
                return scores
        finally:
            engine.dispose()
    finally:
        with admin.connect() as connection:
            connection.execute(text(f'DROP DATABASE "{name}" WITH (FORCE)'))
        admin.dispose()


def main() -> None:
    recorded = json.loads(EXPECTED.read_text(encoding="utf-8")) if EXPECTED.exists() else {}
    recorded[GENERATOR_VERSION] = _score_all()
    EXPECTED.parent.mkdir(exist_ok=True)
    EXPECTED.write_text(
        json.dumps(recorded, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n"
    )
    PAGE.write_text(
        page(recorded[GENERATOR_VERSION], GENERATOR_VERSION), encoding="utf-8", newline="\n"
    )
    print(f"recorded scores for generator version {GENERATOR_VERSION} in {EXPECTED.name}")


if __name__ == "__main__":
    main()
