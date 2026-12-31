"""The state of a review in one place (E31-S1)."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from typer.testing import CliRunner

from onboardkit.api.app import create_app
from onboardkit.cli import app
from onboardkit.datagen.pipeline import DatasetResult
from onboardkit.ingest.submit import submit
from onboardkit.matching.decide import APPROVED, REJECTED, decide, waiting
from onboardkit.review.patterns import decide_all, patterns, select
from onboardkit.review.progress import progress
from tests.review.test_queue import engine, matched

pytestmark = pytest.mark.db
__all__ = ["engine"]


def test_counts_follow_decisions_and_blockers_clear(
    engine: Engine,
    sample_dataset: DatasetResult,
    monkeypatch: pytest.MonkeyPatch,
    test_database_url: str,
) -> None:
    matched(engine, sample_dataset)
    start = progress(engine, "Firm")
    assert start.resolved == 0 and start.waiting > 0
    assert start.blockers == (f"{start.waiting} person pairs wait for a decision",)

    first, second = waiting(engine, "Firm", kind="person").pairs[:2]
    decide(engine, "Firm", [first.number, second.number], APPROVED, who="Priya")
    decide(engine, "Firm", [first.number], REJECTED, who="Sam")
    found = progress(engine, "Firm")
    assert (found.approved, found.rejected, found.waiting) == (1, 1, start.waiting - 2)
    assert found.blockers[-1] == "1 disagreement waits for a lead"

    for pattern in patterns(engine, "Firm"):
        decide_all(engine, "Firm", select(engine, "Firm", pattern.rule, REJECTED), REJECTED, "Sam")
    held = waiting(engine, "Firm", kind="person").pairs  # a conflict: one at a time
    decide(engine, "Firm", [p.number for p in held], REJECTED, who="Sam")
    done = progress(engine, "Firm")
    assert done.waiting == 0 and done.resolved == start.waiting
    assert done.blockers == ("1 disagreement waits for a lead",)

    monkeypatch.setenv("ONBOARDKIT_DATABASE_URL", test_database_url)
    result = CliRunner().invoke(app, ["review", "progress", "--firm", "Firm"])
    assert "not complete" in result.output, result.output
    body = TestClient(create_app(engine)).get("/firms/Firm/progress").json()
    assert body["waiting"] == 0 and body["blockers"]

    submit(engine, sample_dataset.path / "exports", "New")
    assert progress(engine, "New").blockers[-1].endswith("is not standardized")
