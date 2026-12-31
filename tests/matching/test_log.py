"""Every decision is recorded, and the record cannot be rewritten (E25-S1)."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from sqlalchemy import Engine, delete, update
from sqlalchemy.exc import DBAPIError
from typer.testing import CliRunner

from onboardkit.cli import app
from onboardkit.datagen.pipeline import DatasetResult
from onboardkit.db import migrate
from onboardkit.db.engine import make_engine
from onboardkit.ingest.files import SubmissionError
from onboardkit.ingest.submit import submit
from onboardkit.matching.decide import APPROVED, REJECTED, decide, waiting
from onboardkit.matching.store import run_match
from onboardkit.model import tables as t
from onboardkit.model.log import history
from onboardkit.model.thresholds import change
from onboardkit.standardize.apply import standardize

pytestmark = pytest.mark.db


@pytest.fixture
def engine(test_database_url: str, monkeypatch: pytest.MonkeyPatch) -> Iterator[Engine]:
    monkeypatch.setenv("ONBOARDKIT_DATABASE_URL", test_database_url)
    monkeypatch.delenv("ONBOARDKIT_REVIEWER", raising=False)
    migrate.upgrade(test_database_url)
    opened = make_engine(test_database_url)
    try:
        yield opened
    finally:
        opened.dispose()
        migrate.downgrade(test_database_url)


@pytest.fixture
def numbers(engine: Engine, sample_dataset: DatasetResult) -> list[int]:
    submission, _ = submit(engine, sample_dataset.path / "exports", "First")
    standardize(engine, "First", submission.id)
    run_match(engine, "First", submission.id)
    return [pair.number for pair in waiting(engine, "First", kind="person").pairs[:2]]


def test_each_decision_adds_who_what_why_and_what_it_replaced(
    engine: Engine, numbers: list[int]
) -> None:
    decide(engine, "First", numbers, APPROVED, who="Priya", why="same  birthday")
    decide(engine, "First", numbers[:1], REJECTED, who="Sam")

    found = history(engine, "First")
    assert [(e.who, e.action, e.why, e.was) for e in found] == [
        ("Priya", "match approved", "same birthday", None),
        ("Priya", "match approved", "same birthday", None),
        ("Sam", "match rejected", None, "approved"),
    ]
    assert found[0].subject.startswith("person ") and " = " in found[0].subject
    assert found[2].subject == found[0].subject
    assert history(engine, "First", about="crm_contacts.csv")
    assert history(engine, "First", about="100%") == []


def test_a_refused_decision_is_not_recorded(engine: Engine, numbers: list[int]) -> None:
    with pytest.raises(SubmissionError, match="no candidate"):
        decide(engine, "First", [numbers[0], 10**9], APPROVED)
    assert history(engine, "First") == []


def test_thresholds_are_recorded_when_they_change(engine: Engine, numbers: list[int]) -> None:
    change(engine, "First", mapping="0.9", who="Lee")
    change(engine, "First", mapping="0.90", who="Lee")  # nothing changes
    change(engine, "First", merge="0.95", who="Lee", why="trial")
    assert [(e.subject, e.was) for e in history(engine, "First")] == [
        ("thresholds: mapping 0.90, merge off", "mapping off, merge off"),
        ("thresholds: mapping 0.90, merge 0.95", "mapping 0.90, merge off"),
    ]


@pytest.mark.parametrize("statement", [update(t.decision_log), delete(t.decision_log)])
def test_the_record_cannot_be_changed_or_deleted(
    engine: Engine, numbers: list[int], statement: object
) -> None:
    decide(engine, "First", numbers[:1], APPROVED, who="Priya")
    if statement.__class__.__name__ == "Update":
        statement = update(t.decision_log).values(reviewer="Someone Else")
    with pytest.raises(DBAPIError, match="only ever added to"), engine.begin() as connection:
        connection.execute(statement)  # type: ignore[call-overload]
    assert [e.who for e in history(engine, "First")] == ["Priya"]


def test_the_commands(engine: Engine, numbers: list[int]) -> None:
    runner = CliRunner()

    def run(*words: str, **env: str) -> str:
        result = runner.invoke(app, [*words, "--firm", "First"], env=env or None)
        assert result.exit_code == 0, result.output
        return result.output

    assert "0 entries" in run("history")
    run("merge", "approve", str(numbers[0]), "--why", "checked the statements", "--by", "Priya")
    run("merge", "reject", str(numbers[1]), ONBOARDKIT_REVIEWER="Sam")
    output = run("history")
    assert "2 entries" in output
    assert "Priya  match approved" in output and "why: checked the statements" in output
    assert "Sam  match rejected" in output
