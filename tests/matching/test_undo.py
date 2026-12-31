"""A decision can be taken back, and the model is as if it had not been made (E27-S1)."""

from __future__ import annotations

import pytest
from sqlalchemy import Engine
from typer.testing import CliRunner

from onboardkit.cli import app
from onboardkit.datagen.pipeline import DatasetResult
from onboardkit.ingest.files import SubmissionError
from onboardkit.matching.decide import APPROVED, decide, decisions, undo, undo_by_hand, waiting
from onboardkit.model.log import history
from onboardkit.standardize.apply import rebuild
from tests.mapping.test_mapping import engine
from tests.matching.test_apply import snapshot
from tests.matching.test_judge import matched

pytestmark = pytest.mark.db
__all__ = ["engine"]


def test_undoing_and_applying_leaves_the_model_as_it_was(
    engine: Engine, sample_dataset: DatasetResult
) -> None:
    number = matched(engine, sample_dataset)
    before = snapshot(engine)
    pairs = waiting(engine, "Firm", number, "person").pairs
    numbers = [p.number for p in pairs if p.verdict == "match" and p.same_group]
    decide(engine, "Firm", numbers, APPROVED, who="Priya")
    rebuild(engine, "Firm")
    assert snapshot(engine) != before

    assert undo(engine, "Firm", numbers, who="Sam", why="too fast") == len(numbers)
    rebuild(engine, "Firm")
    assert snapshot(engine) == before and decisions(engine, "Firm") == []
    assert {p.number for p in waiting(engine, "Firm", number, "person").pairs} >= set(numbers)
    entries = history(engine, "Firm")
    assert len(entries) == 2 * len(numbers)
    assert (entries[-1].who, entries[-1].action, entries[-1].was) == (
        "Sam",
        "match decision withdrawn",
        "approved",
    )


def test_a_decision_made_by_hand_is_withdrawn_by_the_same_names(
    engine: Engine, sample_dataset: DatasetResult
) -> None:
    number = matched(engine, sample_dataset)
    pair = waiting(engine, "Firm", number, "person").pairs[0]
    decide(engine, "Firm", [pair.number], APPROVED)
    named = decisions(engine, "Firm")[0]
    undo_by_hand(engine, "Firm", named.right, named.left)
    assert decisions(engine, "Firm") == []


def test_where_nothing_was_decided_nothing_changes(
    engine: Engine,
    sample_dataset: DatasetResult,
    monkeypatch: pytest.MonkeyPatch,
    test_database_url: str,
) -> None:
    number = matched(engine, sample_dataset)
    first, second = waiting(engine, "Firm", number, "person").pairs[:2]
    decide(engine, "Firm", [first.number], APPROVED)
    with pytest.raises(SubmissionError, match="nothing was decided"):
        undo(engine, "Firm", [first.number, second.number])
    assert len(decisions(engine, "Firm")) == 1 and len(history(engine, "Firm")) == 1

    monkeypatch.setenv("ONBOARDKIT_DATABASE_URL", test_database_url)
    runner = CliRunner()
    result = runner.invoke(app, ["merge", "undo", str(second.number), "--firm", "Firm"])
    assert result.exit_code == 1, result.output
    result = runner.invoke(app, ["merge", "undo", str(first.number), "--firm", "Firm"])
    assert result.exit_code == 0 and "withdrew 1 decision" in result.output, result.output
