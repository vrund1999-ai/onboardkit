"""Everything needed to decide a pair is shown in one place (E26-S2)."""

from __future__ import annotations

import pytest
from sqlalchemy import Engine
from typer.testing import CliRunner

from onboardkit.cli import app
from onboardkit.datagen.pipeline import DatasetResult
from onboardkit.ingest.files import SubmissionError
from onboardkit.matching.decide import APPROVED, REJECTED, decide, waiting
from onboardkit.review.evidence import show
from tests.review.test_queue import engine, matched

pytestmark = pytest.mark.db
__all__ = ["engine"]


def test_both_sides_show_their_rows_the_evidence_and_earlier_decisions(
    engine: Engine, sample_dataset: DatasetResult
) -> None:
    number = matched(engine, sample_dataset)
    pairs = waiting(engine, "Firm", number, "person").pairs
    pair = next(p for p in pairs if "crm_contacts" in p.right.where + p.left.where)

    found = show(engine, "Firm", pair.number)
    assert found.pair.number == pair.number and found.pair.evidence
    assert found.earlier == ()
    for side in found.sides:
        assert side.rows and all(" row " in row.where and row.values for row in side.rows)
    contact = next(s for s in found.sides if s.slot == "contact")
    assert {"first_name", "last_name"} <= dict(contact.rows[0].values).keys()

    decide(engine, "Firm", [pair.number], APPROVED, who="Priya", why="same street")
    decide(engine, "Firm", [pair.number], REJECTED, who="Sam")
    other = next(p for p in pairs if p.number != pair.number)
    decide(engine, "Firm", [other.number], APPROVED, who="Priya")
    earlier = show(engine, "Firm", pair.number).earlier
    assert [(e.who, e.action) for e in earlier] == [
        ("Priya", "match approved"),
        ("Sam", "match rejected"),
    ]


def test_the_command_and_a_number_that_is_not_the_firms(
    engine: Engine, sample_dataset: DatasetResult
) -> None:
    number = matched(engine, sample_dataset)
    pair = waiting(engine, "Firm", number, "person").pairs[0]
    runner = CliRunner()
    result = runner.invoke(app, ["review", "show", str(pair.number), "--firm", "Firm"])
    assert result.exit_code == 0, result.output
    assert f"#{pair.number}  person" in result.output
    assert result.output.count(" row ") >= 2 and "for: " in result.output

    with pytest.raises(SubmissionError, match="has no candidate"):
        show(engine, "Firm", 10**9)
    result = runner.invoke(app, ["review", "show", "999999999", "--firm", "Firm"])
    assert result.exit_code == 1
