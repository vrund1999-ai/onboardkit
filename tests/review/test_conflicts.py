"""Disagreement is flagged, and a lead clears it (E28-S1)."""

from __future__ import annotations

from datetime import datetime

import pytest
from sqlalchemy import Engine
from typer.testing import CliRunner

from onboardkit.cli import app
from onboardkit.datagen.pipeline import DatasetResult
from onboardkit.ingest.files import SubmissionError
from onboardkit.matching.decide import APPROVED, REJECTED, decide, undo, waiting
from onboardkit.model.log import Entry, history
from onboardkit.review.conflicts import confirm, conflicts, open_conflicts
from tests.review.test_queue import engine, matched

__all__ = ["engine"]


def entries(*said: tuple[str, str]) -> list[Entry]:
    return [
        Entry(datetime(2026, 1, 1), who, action, "person a = b", None, None, number, 1)
        for number, (who, action) in enumerate(said, start=1)
    ]


@pytest.mark.parametrize(
    ("said", "flagged"),
    [
        ((("A", "match approved"), ("B", "match rejected")), 2),
        ((("A", "match approved"), ("B", "match decision withdrawn")), 2),
        ((("A", "match approved"), ("A", "match rejected")), None),
        ((("A", "match approved"), ("B", "match approved")), None),
        ((("A", "match approved"), ("B", "match rejected"), ("A", "match approved")), 3),
        ((("A", "match approved"), ("B", "match rejected"), ("B", "match rejected")), 3),
        (
            (("A", "match approved"), ("B", "match rejected"), ("L", "disagreement confirmed")),
            None,
        ),
        ((("threshold", "match applied by threshold"), ("B", "match rejected")), None),
    ],
)
def test_what_is_flagged(said: tuple[tuple[str, str], ...], flagged: int | None) -> None:
    found = open_conflicts(entries(*said))
    assert [c.latest.number for c in found] == ([] if flagged is None else [flagged])


@pytest.mark.db
def test_a_lead_sees_both_sides_and_clears_the_flag(
    engine: Engine,
    sample_dataset: DatasetResult,
    monkeypatch: pytest.MonkeyPatch,
    test_database_url: str,
) -> None:
    matched(engine, sample_dataset)
    first, second = waiting(engine, "Firm", kind="person").pairs[:2]
    decide(engine, "Firm", [first.number, second.number], APPROVED, who="Priya")
    assert conflicts(engine, "Firm") == []
    decide(engine, "Firm", [first.number], REJECTED, who="Sam", why="two people")
    undo(engine, "Firm", [second.number], who="Sam")
    found = conflicts(engine, "Firm")
    assert [(c.earlier.who, c.latest.who) for c in found] == [("Priya", "Sam")] * 2

    monkeypatch.setenv("ONBOARDKIT_DATABASE_URL", test_database_url)
    runner = CliRunner()
    listed = runner.invoke(app, ["review", "conflicts", "--firm", "Firm"])
    assert "2 disagreements" in listed.output and "two people" in listed.output, listed.output
    assert "2 disagreements" in runner.invoke(app, ["review", "list", "--firm", "Firm"]).output

    number = found[0].latest.number
    result = runner.invoke(app, ["review", "confirm", str(number), "--firm", "Firm", "--by", "Lee"])
    assert result.exit_code == 0, result.output
    assert [c.latest.number for c in conflicts(engine, "Firm")] == [found[1].latest.number]
    last = history(engine, "Firm")[-1]
    assert (last.who, last.action, last.was) == ("Lee", "disagreement confirmed", "rejected")
    with pytest.raises(SubmissionError, match="no disagreement"):
        confirm(engine, "Firm", number)
