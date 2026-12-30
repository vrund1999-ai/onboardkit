"""A person decides on matches, and nothing but the decision changes (E22-S1)."""

from __future__ import annotations

import re
from typing import Any

import pytest
from sqlalchemy import Engine, select
from typer.testing import CliRunner

from onboardkit.cli import app
from onboardkit.datagen.pipeline import DatasetResult
from onboardkit.ingest.files import SubmissionError
from onboardkit.matching.decide import decide, decide_by_hand, decisions, reference, waiting
from onboardkit.matching.mentions import mentions
from onboardkit.matching.store import listed, run_match
from onboardkit.model import tables as t
from tests.mapping.test_mapping import engine
from tests.matching.test_judge import matched

pytestmark = pytest.mark.db
__all__ = ["engine"]


def model(engine: Engine) -> list[Any]:
    with engine.connect() as connection:
        return [
            sorted(tuple(row) for row in connection.execute(select(table)))
            for table in (t.client, t.account_owner, t.alias)
        ]


def test_a_decided_pair_stops_waiting_and_survives_matching_again(
    engine: Engine, sample_dataset: DatasetResult
) -> None:
    number = matched(engine, sample_dataset)
    before, stored = listed(engine, "Firm", number), model(engine)
    first, second = waiting(engine, "Firm", number).pairs[:2]

    assert decide(engine, "Firm", [first.number], "approved") == 1
    assert decide(engine, "Firm", [second.number], "approved") == 1
    assert decide(engine, "Firm", [second.number], "rejected") == 1  # deciding again replaces

    left = waiting(engine, "Firm", number).pairs
    assert len(left) == sum(p.verdict != "different" for p in before.pairs) - 2
    assert model(engine) == stored
    after = listed(engine, "Firm", number)
    assert [(p.verdict, p.same_group) for p in after.pairs] == [
        (p.verdict, p.same_group) for p in before.pairs
    ]

    run_match(engine, "Firm", number)
    again = {(p.left.key, p.right.key): p for p in listed(engine, "Firm", number).pairs}
    assert again[first.left.key, first.right.key].number != first.number
    assert again[first.left.key, first.right.key].decision == "approved"
    assert again[second.left.key, second.right.key].decision == "rejected"
    assert [d.decision for d in decisions(engine, "Firm", number)] == ["approved", "rejected"]


def test_two_mentions_that_were_not_paired_can_be_decided_on_by_name(
    engine: Engine, sample_dataset: DatasetResult
) -> None:
    number = matched(engine, sample_dataset)
    with engine.connect() as connection:
        found = mentions(connection, "Firm", number)
    paired = {frozenset((p.left.key, p.right.key)) for p in listed(engine, "Firm", number).pairs}
    people = [m for m in found if m.kind == "person"]
    household = next(m for m in found if m.kind == "household")
    one = people[0]
    other = next(
        m
        for m in people[1:]
        if frozenset(((one.record_id, one.slot), (m.record_id, m.slot))) not in paired
    )

    decide_by_hand(engine, "Firm", reference(other), reference(one), "approved")
    decide_by_hand(engine, "Firm", reference(one), reference(other), "rejected")
    assert [d.decision for d in decisions(engine, "Firm")] == ["rejected"]  # one pair, either way

    for left, right, why in (
        (reference(one), reference(one), "two different"),
        (reference(one), reference(household), "cannot be matched"),
        (reference(one), "nowhere.csv:2:contact", "no mention"),
    ):
        with pytest.raises(SubmissionError, match=why):
            decide_by_hand(engine, "Firm", left, right, "approved")


def test_one_unknown_number_decides_nothing_and_another_firm_cannot_decide(
    engine: Engine,
    sample_dataset: DatasetResult,
    monkeypatch: pytest.MonkeyPatch,
    test_database_url: str,
) -> None:
    matched(engine, sample_dataset)
    monkeypatch.setenv("ONBOARDKIT_DATABASE_URL", test_database_url)
    first = waiting(engine, "Firm").pairs[0].number

    result = CliRunner().invoke(app, ["merge", "approve", str(first), "999999", "--firm", "Firm"])
    assert result.exit_code == 1 and "no candidate 999999" in result.output
    assert decisions(engine, "Firm") == []
    result = CliRunner().invoke(app, ["merge", "approve", str(first), "--firm", "Other"])
    assert result.exit_code == 1, result.output

    result = CliRunner().invoke(app, ["merge", "approve", str(first), "--firm", "Firm"])
    assert result.exit_code == 0, result.output
    assert "approved 1 candidate; nothing in the model changed" in result.output
    shown = CliRunner().invoke(app, ["merge", "waiting", "--firm", "Firm"]).output
    assert not re.search(rf"#{first}\b", shown)
    assert "[approved]" in CliRunner().invoke(app, ["matches", "--firm", "Firm"]).output
