"""Ask the AI service once for everything the suggestion scores need, and record it (E24-S2).

This is billed and needs your own credential. It sends synthetic data only, as E18 says what may
be sent: 10 requests about columns and up to 40 about pairs of records.
It needs the database server (``docker compose up -d --wait db``) and works in a database of its
own, which it drops. Commit what it writes under ``tests/``.

Usage, from the repository root:
    ONBOARDKIT_AI=record python scripts/record_ai_answers.py
In PowerShell: ``$env:ONBOARDKIT_AI="record"`` first.
"""

from __future__ import annotations

import json
import secrets
import sys
import tempfile
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.engine import make_url

from onboardkit.assist.record import MissingRecordingError, mode
from onboardkit.db import migrate
from onboardkit.db.engine import make_engine
from onboardkit.db.settings import database_url
from onboardkit.evaluate.suggestions import NotAskedError, measure_suggestions

ROOT = Path(__file__).resolve().parents[1]
EXPECTED = ROOT / "tests/evaluate/expected/suggestions.json"


def main() -> None:
    if mode() not in ("record", "replay"):
        sys.exit("set ONBOARDKIT_AI=record (billed) or replay (from what is recorded)")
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
                scores = measure_suggestions(engine, Path(tmp))
        except (NotAskedError, MissingRecordingError) as error:
            sys.exit(f"stopped: {error}")
        finally:
            engine.dispose()
    finally:
        with admin.connect() as connection:
            connection.execute(text(f'DROP DATABASE "{name}" WITH (FORCE)'))
        admin.dispose()
    EXPECTED.write_text(
        json.dumps(scores, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n"
    )
    print(json.dumps(scores, indent=2, sort_keys=True))
    print(f"recorded in {EXPECTED.relative_to(ROOT).as_posix()}")


if __name__ == "__main__":
    main()
