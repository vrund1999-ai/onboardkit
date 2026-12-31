"""A firm says what may happen without a person, and nothing else does (E22-S3)."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from sqlalchemy import Engine, select, update
from typer.testing import CliRunner

from onboardkit.cli import app
from onboardkit.datagen.pipeline import DatasetResult
from onboardkit.ingest.files import SubmissionError
from onboardkit.matching.decide import decide, decisions, waiting
from onboardkit.matching.store import listed
from onboardkit.model import tables as t
from onboardkit.model.log import history
from onboardkit.model.thresholds import Thresholds, change, shown
from onboardkit.standardize.apply import rebuild, standardize
from tests.mapping.test_mapping import engine
from tests.matching.test_apply import snapshot
from tests.matching.test_judge import matched

pytestmark = pytest.mark.db
__all__ = ["engine"]


def applied(engine: Engine) -> list[Any]:
    with engine.connect() as connection:
        return list(connection.execute(select(t.threshold_merge)))


def test_with_nothing_set_nothing_is_merged(engine: Engine, sample_dataset: DatasetResult) -> None:
    matched(engine, sample_dataset)
    before = snapshot(engine)
    assert shown(engine, "Firm") == Thresholds()

    done = rebuild(engine, "Firm")[1].applied
    assert (done.contacts_combined, done.owners_added, done.by_threshold) == (0, 0, ())
    assert snapshot(engine) == before and applied(engine) == []


def test_only_matches_at_the_threshold_that_the_rules_grouped_are_applied(
    engine: Engine, sample_dataset: DatasetResult
) -> None:
    number = matched(engine, sample_dataset)
    person = [p for p in listed(engine, "Firm", number).pairs if p.kind == "person"]
    sure = [p for p in person if p.verdict == "match" and p.same_group and p.confidence >= 0.95]
    assert sure and len(sure) < len(person), "the sample should have pairs on both sides"
    # As if the rules had kept one out of its group.
    held = sure[0]
    with engine.begin() as connection:
        connection.execute(
            update(t.match_candidate)
            .where(t.match_candidate.c.id == held.number)
            .values(same_group=False)
        )

    change(engine, "Firm", mapping="0.9", merge="0.95")
    done = rebuild(engine, "Firm")[1].applied
    assert done.by_threshold
    by_keys = {(p.left.key, p.right.key): p for p in person}
    for row in applied(engine):
        pair = by_keys[(row.left_record_id, row.left_slot), (row.right_record_id, row.right_slot)]
        assert pair.verdict == "match" and row.confidence >= Decimal("0.95")
        assert pair.number != held.number

    shown_as = {p.number for p in listed(engine, "Firm", number).pairs if p.by_threshold}
    assert shown_as and not shown_as & {p.number for p in waiting(engine, "Firm", number).pairs}
    assert any(d.decision.startswith("by threshold") for d in decisions(engine, "Firm"))


def test_a_rejection_wins_and_turning_it_off_takes_the_merges_back(
    engine: Engine, sample_dataset: DatasetResult
) -> None:
    number = matched(engine, sample_dataset)
    before = snapshot(engine)
    change(engine, "Firm", mapping="0.9", merge="0.9")
    rebuild(engine, "Firm")
    first = next(p for p in listed(engine, "Firm", number).pairs if p.by_threshold)

    decide(engine, "Firm", [first.number], "rejected")
    rebuild(engine, "Firm")
    pairs = {p.number: p for p in listed(engine, "Firm", number).pairs}
    assert pairs[first.number].decision == "rejected" and not pairs[first.number].by_threshold

    change(engine, "Firm", merge="off")
    rebuild(engine, "Firm")
    assert snapshot(engine) == before and applied(engine) == []


def test_a_merge_threshold_is_never_below_the_mapping_one(
    engine: Engine,
    sample_dataset: DatasetResult,
    monkeypatch: pytest.MonkeyPatch,
    test_database_url: str,
) -> None:
    matched(engine, sample_dataset)
    for given, why in (
        ({"merge": "0.9"}, "needs a mapping threshold"),
        ({"mapping": "0.9", "merge": "0.8"}, "needs a mapping threshold"),
        ({"mapping": "1.5"}, "from 0 to 1"),
        ({"mapping": "0.999"}, "two decimals"),
        ({"mapping": "nan"}, "from 0 to 1"),
    ):
        with pytest.raises(SubmissionError, match=why):
            change(engine, "Firm", **given)
    assert shown(engine, "Firm") == Thresholds()

    monkeypatch.setenv("ONBOARDKIT_DATABASE_URL", test_database_url)
    cli = CliRunner()
    result = cli.invoke(app, ["settings", "set", "--firm", "Firm", "--mapping", "0.9"])
    assert result.exit_code == 0, result.output
    assert "mapping: 0.90 or above" in result.output and "merge: off" in result.output
    result = cli.invoke(app, ["settings", "set", "--firm", "Firm", "--merge", "0.5"])
    assert result.exit_code == 1, result.output


def test_what_a_threshold_applies_and_takes_back_is_recorded_once(
    engine: Engine, sample_dataset: DatasetResult
) -> None:
    number = matched(engine, sample_dataset)
    change(engine, "Firm", mapping="0.9", merge="0.95")

    def merges() -> list[Any]:
        return [e for e in history(engine, "Firm") if e.action.startswith("match ")]

    done = rebuild(engine, "Firm")[1].applied
    first = merges()
    assert len(first) == len(done.by_threshold) > 0
    assert {(e.who, e.action) for e in first} == {("threshold", "match applied by threshold")}
    assert {e.why for e in first} <= {"confidence 0.95", "confidence 0.98"}
    assert all(e.subject.startswith("person ") and " = " in e.subject for e in first)

    rebuild(engine, "Firm")
    standardize(engine, "Firm", number)
    assert merges() == first

    change(engine, "Firm", merge="off")
    rebuild(engine, "Firm")
    taken = merges()[len(first) :]
    assert {e.action for e in taken} == {"match no longer applied by threshold"}
    assert sorted(e.subject for e in taken) == sorted(e.subject for e in first)
