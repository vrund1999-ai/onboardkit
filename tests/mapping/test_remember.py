"""A mapping a person confirmed is offered again, without the service (E23-S1)."""

from __future__ import annotations

import pytest
from sqlalchemy import Engine, select

from onboardkit.datagen.pipeline import DatasetResult
from onboardkit.mapping import store, suggest, table
from onboardkit.model import tables as t
from onboardkit.model.log import history
from onboardkit.model.thresholds import change
from onboardkit.standardize.apply import standardize
from tests.mapping.test_mapping import datasets, engine, mappings_from_keys, submitted

pytestmark = pytest.mark.db
__all__ = ["datasets", "engine"]  # fixtures shared with the tests of mapping by hand

# The service is off in these tests, so a proposal can only come from what is remembered.


@pytest.fixture(autouse=True)
def off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ONBOARDKIT_AI", "off")


def mapped_by_hand(
    engine: Engine, datasets: tuple[DatasetResult, DatasetResult], firm: str
) -> dict[str, tuple[str, list[store.Entry]]]:
    known, unfamiliar = datasets
    answers = mappings_from_keys(known.path, unfamiliar.path)
    number = submitted(engine, unfamiliar, firm)
    for path, (layout, entries) in answers.items():
        store.propose(engine, firm, number, path, layout, entries)
        store.approve(engine, firm, number, path)
    return answers


def standing(
    engine: Engine, firm: str, number: int
) -> dict[str, tuple[str, dict[str, str | None]]]:
    found = {}
    with engine.connect() as connection:
        for file in store.overview(engine, firm, number):
            stored = table.stored_file(connection, firm, number, file.path)
            newest = store.latest(connection, stored)
            assert newest.origin == "remembered"
            assert {e["reason"] for e in newest.columns} == {"confirmed before"}
            found[file.path] = (newest.layout, {e["header"]: e["to"] for e in newest.columns})
    return found


def test_a_second_firm_with_the_same_layout_needs_no_answers(
    engine: Engine, datasets: tuple[DatasetResult, DatasetResult]
) -> None:
    answers = mapped_by_hand(engine, datasets, "First")
    number = submitted(engine, datasets[1], "Second")

    asked = suggest.suggest_submission(engine, "Second", number)
    assert [a.proposed for a in asked] == [True] * len(answers)
    assert all(a.note.endswith("as confirmed before") for a in asked)
    assert standing(engine, "Second", number) == {
        path: (layout, {e.header: e.to for e in entries})
        for path, (layout, entries) in answers.items()
    }
    # Offered, not applied.
    assert {f.state for f in store.overview(engine, "Second", number)} == {"proposed"}
    for path in answers:
        store.approve(engine, "Second", number, path)
    standardize(engine, "Second", number)


def test_a_firm_with_a_mapping_threshold_approves_it_at_once_and_that_is_not_remembered(
    engine: Engine, datasets: tuple[DatasetResult, DatasetResult]
) -> None:
    mapped_by_hand(engine, datasets, "First")
    number = submitted(engine, datasets[1], "Second")
    change(engine, "Second", mapping="1")

    suggest.suggest_submission(engine, "Second", number)
    states = {f.state for f in store.overview(engine, "Second", number)}
    assert states == {"approved by threshold"}
    with engine.connect() as connection:
        c = t.column_mapping.c
        by = connection.execute(select(c.approved_by).where(c.origin == "remembered")).scalars()
        assert set(by) == {"threshold"}


def test_only_what_a_person_approved_is_remembered_and_only_for_the_same_headers(
    engine: Engine, datasets: tuple[DatasetResult, DatasetResult]
) -> None:
    known, unfamiliar = datasets
    number = submitted(engine, unfamiliar, "First")
    path, (layout, entries) = next(iter(mappings_from_keys(known.path, unfamiliar.path).items()))
    second = submitted(engine, unfamiliar, "Second")

    store.propose(engine, "First", number, path, layout, entries)
    assert not suggest.suggest_file(engine, "Second", second, path).proposed  # only proposed
    store.approve(engine, "First", number, path, by="threshold")
    assert not suggest.suggest_file(engine, "Second", second, path).proposed

    store.propose(engine, "First", number, path, layout, entries)
    store.approve(engine, "First", number, path)
    headers = [e.header for e in entries]
    with engine.connect() as connection:
        found = table.stored_file(connection, "Second", second, path)
        assert store.remembered(connection, found, headers) is not None
        assert store.remembered(connection, found, headers[::-1]) is not None  # order is free
        assert store.remembered(connection, found, headers[:-1]) is None
        assert store.remembered(connection, found, [*headers, "One More"]) is None
        assert store.remembered(connection, found, [headers[0].upper(), *headers[1:]]) is None


def test_the_newest_answer_wins_and_a_rejected_one_is_not_offered_again(
    engine: Engine, datasets: tuple[DatasetResult, DatasetResult]
) -> None:
    answers = mapped_by_hand(engine, datasets, "First")
    path, (layout, entries) = next(iter(answers.items()))
    second = submitted(engine, datasets[1], "Second")

    assert suggest.suggest_file(engine, "Second", second, path).proposed
    store.reject(engine, "Second", second, path)
    assert not suggest.suggest_file(engine, "Second", second, path).proposed

    # A corrected answer is a different mapping, so it is offered.
    store.propose(engine, "Second", second, path, layout, entries)
    store.approve(engine, "Second", second, path)
    third = submitted(engine, datasets[1], "Third")
    assert suggest.suggest_file(engine, "Third", third, path).proposed


def test_mapping_decisions_are_recorded(
    engine: Engine, datasets: tuple[DatasetResult, DatasetResult]
) -> None:
    known, unfamiliar = datasets
    number = submitted(engine, unfamiliar, "Recorded")
    path, (layout, entries) = next(iter(mappings_from_keys(known.path, unfamiliar.path).items()))

    store.propose(engine, "Recorded", number, path, layout, entries, who="Priya")
    store.reject(engine, "Recorded", number, path, who="Sam", why="wrong balance column")
    store.propose(engine, "Recorded", number, path, layout, entries, who="Priya")
    store.approve(engine, "Recorded", number, path, who="Sam")

    found = history(engine, "Recorded")
    assert [(e.who, e.action, e.why) for e in found] == [
        ("Priya", "mapping proposed", None),
        ("Sam", "mapping rejected", "wrong balance column"),
        ("Priya", "mapping proposed", None),
        ("Sam", "mapping approved", None),
    ]
    assert {e.subject for e in found} == {f"mapping of {path} as {layout}"}

    # A threshold's approval is its own, and what is offered from memory is nobody's decision.
    second = submitted(engine, unfamiliar, "By Threshold")
    change(engine, "By Threshold", mapping="1", who="Lee")
    suggest.suggest_file(engine, "By Threshold", second, path)
    assert [(e.who, e.action) for e in history(engine, "By Threshold")] == [
        ("Lee", "thresholds set"),
        ("threshold", "mapping approved"),
    ]
