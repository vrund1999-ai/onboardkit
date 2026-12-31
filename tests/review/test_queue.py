"""What waits for a person is listed, what matters most first (E26-S1)."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy import Engine
from typer.testing import CliRunner

from onboardkit.cli import app
from onboardkit.datagen.config import resolve_config
from onboardkit.datagen.pipeline import DatasetResult, generate_dataset
from onboardkit.db import migrate
from onboardkit.db.engine import make_engine
from onboardkit.ingest.submit import submit
from onboardkit.matching.decide import APPROVED, decide, waiting
from onboardkit.matching.store import run_match
from onboardkit.review.queue import review_queue
from onboardkit.standardize.apply import standardize
from tests.mapping.test_mapping import submitted

pytestmark = pytest.mark.db


@pytest.fixture
def engine(test_database_url: str, monkeypatch: pytest.MonkeyPatch) -> Iterator[Engine]:
    monkeypatch.setenv("ONBOARDKIT_DATABASE_URL", test_database_url)
    migrate.upgrade(test_database_url)
    opened = make_engine(test_database_url)
    try:
        yield opened
    finally:
        opened.dispose()
        migrate.downgrade(test_database_url)


def matched(engine: Engine, dataset: DatasetResult) -> int:
    submission, _ = submit(engine, dataset.path / "exports", "Firm")
    standardize(engine, "Firm", submission.id)
    run_match(engine, "Firm", submission.id)
    return submission.id


def test_every_undecided_person_pair_is_queued_by_what_is_at_stake(
    engine: Engine, sample_dataset: DatasetResult
) -> None:
    number = matched(engine, sample_dataset)
    open_pairs = waiting(engine, "Firm", number, "person").pairs
    queue = review_queue(engine, "Firm", limit=10**6)

    assert queue.files == () and queue.matched_submission == number
    assert queue.total_pairs == len(queue.pairs) == len(open_pairs)
    assert {i.pair.number for i in queue.pairs} == {p.number for p in open_pairs}
    stakes = [i.at_stake for i in queue.pairs]
    assert stakes == sorted(stakes, reverse=True) and stakes[0] > 0

    first = queue.pairs[0].pair.number
    decide(engine, "Firm", [first], APPROVED)
    after = review_queue(engine, "Firm", limit=3)
    assert len(after.pairs) == 3 and after.total_pairs == len(open_pairs) - 1
    assert first not in {i.pair.number for i in after.pairs}


def test_files_that_need_a_mapping_come_first_the_largest_first(
    engine: Engine, tmp_path: Path
) -> None:
    config = resolve_config(
        "typical", "sample", 42, overrides={"unfamiliar": {"level": "believable"}}
    )
    submitted(engine, generate_dataset(config, tmp_path), "Firm")
    queue = review_queue(engine, "Firm")
    assert len(queue.files) == 5 and {f.state for f in queue.files} == {"unmapped"}
    rows = [f.rows for f in queue.files]
    assert rows == sorted(rows, reverse=True) and rows[-1] > 0
    assert queue.pairs == () and queue.matched_submission is None


def test_the_command(engine: Engine, sample_dataset: DatasetResult) -> None:
    runner = CliRunner()
    matched(engine, sample_dataset)
    result = runner.invoke(app, ["review", "list", "--firm", "Firm", "--limit", "3"])
    assert result.exit_code == 0, result.output
    assert "person pairs waiting" in result.output and result.output.count("at stake") == 3
    result = runner.invoke(app, ["review", "list", "--firm", "Nobody"])
    assert result.exit_code == 1
