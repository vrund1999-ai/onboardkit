"""An approved mapping can be taken back (E27-S2)."""

from __future__ import annotations

from typing import Any

import pytest
from sqlalchemy import Engine, select
from typer.testing import CliRunner

from onboardkit.cli import app
from onboardkit.datagen.pipeline import DatasetResult
from onboardkit.ingest.files import SubmissionError
from onboardkit.mapping import store, suggest
from onboardkit.matching.decide import APPROVED, decide, decisions, waiting
from onboardkit.matching.store import listed, run_match
from onboardkit.model import tables as t
from onboardkit.model.log import history
from onboardkit.review.queue import review_queue
from onboardkit.standardize.apply import standardize
from tests.mapping.test_mapping import datasets, engine, mappings_from_keys, submitted

pytestmark = pytest.mark.db
__all__ = ["datasets", "engine"]

MODEL = (t.household, t.client, t.account, t.account_owner, t.balance, t.holding)


def counts(engine: Engine) -> list[int]:
    with engine.connect() as connection:
        return [len(connection.execute(select(table)).all()) for table in MODEL]


def rows(engine: Engine, path: str) -> list[Any]:
    r = t.source_record.c
    with engine.connect() as connection:
        return [
            tuple(row)
            for row in connection.execute(
                select(r.id, r.role, r.filled, r.standardized, r.unused_reason)
                .where(r.file == path)
                .order_by(r.id)
            )
        ]


def test_withdrawing_puts_the_file_and_the_model_back(
    engine: Engine,
    datasets: tuple[DatasetResult, DatasetResult],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    known, unfamiliar = datasets
    answers = mappings_from_keys(known.path, unfamiliar.path)
    number = submitted(engine, unfamiliar, "Back")
    held = "custodian/custodian_positions.csv"
    for path, (layout, entries) in answers.items():
        if path != held:
            store.propose(engine, "Back", number, path, layout, entries)
            store.approve(engine, "Back", number, path)
    standardize(engine, "Back", number)
    before, stored = counts(engine), rows(engine, held)

    layout, entries = answers[held]
    store.propose(engine, "Back", number, held, layout, entries)
    store.approve(engine, "Back", number, held)
    standardize(engine, "Back", number)
    assert counts(engine) != before

    assert store.withdraw(engine, "Back", number, held, who="Sam", why="wrong file")
    assert counts(engine) == before
    assert rows(engine, held) == stored
    assert [f.path for f in review_queue(engine, "Back").files] == [held]
    last = history(engine, "Back")[-1]
    assert (last.who, last.action, last.why) == ("Sam", "mapping withdrawn", "wrong file")
    with pytest.raises(SubmissionError, match=r"no mapping .* is approved"):
        store.withdraw(engine, "Back", number, held)

    # It is not offered from memory again, for this file or another firm's.
    headers = [e.header for e in entries]
    with engine.connect() as connection:
        found = store.table.stored_file(connection, "Back", number, held)
        assert store.remembered(connection, found, headers) is None
    monkeypatch.setenv("ONBOARDKIT_AI", "off")
    other = submitted(engine, unfamiliar, "Other")
    assert not suggest.suggest_file(engine, "Other", other, held).note.endswith("before")


def test_matching_that_named_the_withdrawn_rows_is_dropped(
    engine: Engine,
    datasets: tuple[DatasetResult, DatasetResult],
    monkeypatch: pytest.MonkeyPatch,
    test_database_url: str,
) -> None:
    known, unfamiliar = datasets
    number = submitted(engine, unfamiliar, "Matched")
    answers = mappings_from_keys(known.path, unfamiliar.path)
    for path, (layout, entries) in answers.items():
        store.propose(engine, "Matched", number, path, layout, entries)
        store.approve(engine, "Matched", number, path)
    standardize(engine, "Matched", number)
    run_match(engine, "Matched", number)
    pairs = waiting(engine, "Matched", number, "person").pairs
    withdrawn = "crm/crm_contacts.csv"
    named = next(p for p in pairs if withdrawn in p.left.where + p.right.where)
    decide(engine, "Matched", [named.number], APPROVED)

    monkeypatch.setenv("ONBOARDKIT_DATABASE_URL", test_database_url)
    command = ["mapping", "withdraw", str(number), "--file", withdrawn, "--firm", "Matched"]
    result = CliRunner().invoke(app, command)
    assert result.exit_code == 0, result.output
    assert "built again without it" in result.output
    left = listed(engine, "Matched", number).pairs
    assert len(left) > 0 and not any(withdrawn in p.left.where + p.right.where for p in left)
    assert decisions(engine, "Matched") == []
    review_queue(engine, "Matched")
    result = CliRunner().invoke(app, command)
    assert result.exit_code == 1, result.output
