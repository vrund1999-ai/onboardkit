"""Severity, order, and what is recorded about an exception (E33)."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from sqlalchemy import Engine, delete
from sqlalchemy.exc import DatabaseError
from typer.testing import CliRunner

from onboardkit.cli import app
from onboardkit.datagen.pipeline import DatasetResult
from onboardkit.ingest.files import SubmissionError
from onboardkit.ingest.submit import submit
from onboardkit.model import tables as t
from onboardkit.reconcile.find import DIFFERS, MISSING, Finding
from onboardkit.reconcile.work import (
    ACCEPTED,
    ASSIGNED,
    FIXED,
    NOTED,
    REOPENED,
    Entry,
    history,
    judged,
    record,
    severity,
    worklist,
)
from onboardkit.standardize.apply import standardize
from tests.review.test_queue import engine

__all__ = ["engine"]


def balance(value: str, material: bool = True) -> Finding:
    return Finding(DIFFERS, "A1", "balance", "crm", "custodian", "100000.00", value, material)


def entry(action: str, submission: int = 1, value: str = "1.00") -> Entry:
    return Entry(submission, datetime.now(UTC), "Priya", action, "x", "100000.00", value)


def test_severity_follows_the_source_and_the_size_of_the_gap() -> None:
    lacks = [
        severity(Finding(MISSING, "A1", "", source, "custodian"))
        for source in ("custodian", "crm", "book_of_business")
    ]
    assert lacks == ["high", "medium", "low"]
    assert severity(balance("98000.00")) == "high"
    assert severity(balance("99000.00")) == "medium"
    assert severity(balance("99999.00", material=False)) == "low"


def test_accepting_holds_while_the_values_do_and_fixing_for_one_submission() -> None:
    same, changed = balance("1.00"), balance("2.00")
    assert judged(same, [entry(ACCEPTED)], 9).status == ACCEPTED
    again = judged(changed, [entry(ACCEPTED)], 9)
    assert (again.status, again.reopened) == ("open", True)
    assert judged(same, [entry(FIXED, submission=1)], 1).status == FIXED
    assert judged(same, [entry(FIXED, submission=1)], 2).reopened
    undone = judged(same, [entry(ACCEPTED), entry(REOPENED)], 1)
    assert (undone.status, undone.reopened) == ("open", False)


@pytest.mark.db
def test_the_list_is_worked_and_the_record_survives_a_rebuild(
    engine: Engine,
    sample_dataset: DatasetResult,
    monkeypatch: pytest.MonkeyPatch,
    test_database_url: str,
) -> None:
    submission, _ = submit(engine, sample_dataset.path / "exports", "Firm")
    standardize(engine, "Firm", submission.id)
    items = worklist(engine, "Firm")
    ranks = [("high", "medium", "low").index(i.severity) for i in items]
    assert ranks == sorted(ranks)
    first, second = items[0].key, items[1].key

    record(engine, "Firm", first, ASSIGNED, "Priya", "Sam")
    record(engine, "Firm", first, NOTED, "Sam", "asked the custodian")
    record(engine, "Firm", first, ACCEPTED, "Priya", "known transfer")
    record(engine, "Firm", second, FIXED, "Priya")
    with pytest.raises(SubmissionError, match="say why"):
        record(engine, "Firm", second, ACCEPTED, "Priya", " ")
    with pytest.raises(SubmissionError, match="no exception"):
        record(engine, "Firm", "A0:balance:crm", FIXED, "Priya")

    standardize(engine, "Firm", submission.id)
    after = {i.key: i for i in worklist(engine, "Firm")}
    assert (after[first].status, after[first].assignee) == (ACCEPTED, "Sam")
    assert after[first].note == "asked the custodian"
    assert after[second].status == FIXED
    assert [e.action for e in history(engine, "Firm", first)] == [ASSIGNED, NOTED, ACCEPTED]
    with pytest.raises(DatabaseError, match="only ever added to"), engine.begin() as connection:
        connection.execute(delete(t.exception_log))

    monkeypatch.setenv("ONBOARDKIT_DATABASE_URL", test_database_url)
    cli = CliRunner()
    shown = cli.invoke(app, ["reconcile", "show", "--firm", "Firm"])
    assert f"{len(items) - 2} open exceptions, 2 closed" in shown.output, shown.output
    for command in (
        ("assign", second, "--to", "Sam", "--by", "Priya"),
        ("note", second, "--why", "w", "--by", "Priya"),
        ("accept", second, "--why", "w", "--by", "Priya"),
        ("fixed", second, "--by", "Priya"),
        ("reopen", second, "--by", "Priya"),
        ("history", second),
    ):
        result = cli.invoke(app, ["reconcile", *command, "--firm", "Firm"])
        assert result.exit_code == 0, result.output
