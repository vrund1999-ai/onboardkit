"""Pairs that are alike are decided together, but never past a conflict (E27-S3)."""

from __future__ import annotations

from collections.abc import Callable

import pytest
from sqlalchemy import Engine
from typer.testing import CliRunner

from onboardkit.cli import app
from onboardkit.datagen.pipeline import DatasetResult
from onboardkit.matching.decide import APPROVED, REJECTED, decisions, waiting
from onboardkit.matching.rules import Key
from onboardkit.matching.store import Pair, Side
from onboardkit.model.log import history
from onboardkit.review.patterns import choose, patterns, select
from tests.review.test_queue import engine, matched

__all__ = ["engine"]


def pair(a: int, b: int, confidence: float = 0.5) -> Pair:
    left, right = (Side((n, "contact"), f"row {n}", "contact", "N") for n in (a, b))
    return Pair("person", left, right, "name_alone", "uncertain", confidence, False, ())


def apart(*conflicting: tuple[int, int]) -> Callable[[Key, Key], bool]:
    both = {frozenset(c) for c in conflicting}
    return lambda x, y: frozenset((x[0], y[0])) in both


def chosen(found: tuple[Pair, ...]) -> list[tuple[int, int]]:
    return [(p.left.key[0], p.right.key[0]) for p in found]


def test_a_pair_that_would_join_conflicting_records_is_held() -> None:
    # 1 and 3 conflict. 3 is already joined to 2, so 1 = 2 would bring them together.
    joined = [((2, "contact"), (3, "contact"))]
    found = choose([pair(1, 2), pair(4, 5)], joined, apart((1, 3)), joining=True)
    assert (chosen(found.chosen), chosen(found.held)) == ([(4, 5)], [(1, 2)])


def test_a_chain_of_approvals_stops_at_the_conflict_and_rejections_do_not_chain() -> None:
    pairs = [pair(1, 2, 0.9), pair(2, 3, 0.5)]
    found = choose(pairs, [], apart((1, 3)), joining=True)
    assert (chosen(found.chosen), chosen(found.held)) == ([(1, 2)], [(2, 3)])
    assert chosen(choose(pairs, [], apart((1, 3)), joining=False).chosen) == [(1, 2), (2, 3)]


@pytest.mark.db
def test_only_with_yes_is_anything_decided_and_exactly_that_rule(
    engine: Engine,
    sample_dataset: DatasetResult,
    monkeypatch: pytest.MonkeyPatch,
    test_database_url: str,
) -> None:
    matched(engine, sample_dataset)
    found = patterns(engine, "Firm")
    assert found and [p.pairs for p in found] == sorted((p.pairs for p in found), reverse=True)
    assert sum(p.pairs for p in found) == len(waiting(engine, "Firm", kind="person").pairs)
    rule = found[0].rule
    selected = select(engine, "Firm", rule, APPROVED)
    assert selected.chosen
    assert len(selected.chosen) + len(selected.held) == found[0].pairs

    monkeypatch.setenv("ONBOARDKIT_DATABASE_URL", test_database_url)
    runner = CliRunner()
    command = ["review", "approve-all", "--rule", rule, "--firm", "Firm"]
    result = runner.invoke(app, command)
    assert result.exit_code == 0, result.output
    assert "nothing was decided" in result.output
    assert f"would approve {len(selected.chosen)} " in result.output
    assert decisions(engine, "Firm") == []

    result = runner.invoke(app, [*command, "--yes", "--by", "Priya"])
    assert result.exit_code == 0, result.output
    assert len(decisions(engine, "Firm")) == len(selected.chosen) == len(history(engine, "Firm"))
    left = waiting(engine, "Firm", kind="person").pairs
    assert [p for p in left if p.rule == rule] == [
        p for p in left if p.number in {h.number for h in selected.held}
    ]

    other = next(p.rule for p in found[1:])
    result = runner.invoke(
        app, ["review", "reject-all", "--rule", other, "--firm", "Firm", "--yes"]
    )
    assert result.exit_code == 0, result.output
    assert any(d.decision == REJECTED for d in decisions(engine, "Firm"))
    result = runner.invoke(app, ["review", "approve-all", "--rule", "nope", "--firm", "Firm"])
    assert result.exit_code == 1, result.output
