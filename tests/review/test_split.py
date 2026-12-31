"""One record can be taken out of its group, and the others stay together (E27-S4)."""

from __future__ import annotations

import pytest
from sqlalchemy import Engine, func, select
from typer.testing import CliRunner

from onboardkit.cli import app
from onboardkit.datagen.pipeline import DatasetResult
from onboardkit.ingest.files import SubmissionError
from onboardkit.matching.decide import decide_by_hand, decisions, latest_matched
from onboardkit.matching.mentions import Mention, mentions, reference
from onboardkit.model import tables as t
from onboardkit.model.log import history
from onboardkit.review.split import split
from onboardkit.standardize.apply import rebuild
from tests.review.test_queue import engine, matched

pytestmark = pytest.mark.db
__all__ = ["engine"]


def clients(engine: Engine) -> int:
    with engine.connect() as connection:
        return int(connection.execute(select(func.count()).select_from(t.client)).scalar_one())


def contacts(engine: Engine) -> list[str]:
    with engine.connect() as connection:
        number = latest_matched(connection, "Firm")
        found: list[Mention] = list(mentions(connection, "Firm", number))
    return [reference(m) for m in found if m.slot == "contact"]


def test_the_record_leaves_and_the_others_stay_together(
    engine: Engine,
    sample_dataset: DatasetResult,
    monkeypatch: pytest.MonkeyPatch,
    test_database_url: str,
) -> None:
    matched(engine, sample_dataset)
    rebuild(engine, "Firm")
    before = clients(engine)
    middle, one, two, alone = contacts(engine)[:4]
    # The other two are joined only through the one in the middle.
    decide_by_hand(engine, "Firm", middle, one, "approved")
    decide_by_hand(engine, "Firm", middle, two, "approved")
    rebuild(engine, "Firm")
    assert clients(engine) == before - 2

    with pytest.raises(SubmissionError, match="not joined to any other"):
        split(engine, "Firm", alone)
    found = split(engine, "Firm", middle, who="Sam", why="another person")
    assert {one, two} <= set(found.apart_from)
    assert [set(pair) for pair in found.joined] == [{one, two}]
    rebuild(engine, "Firm")
    assert clients(engine) == before - 1

    made = {(frozenset((d.left, d.right)), d.decision) for d in decisions(engine, "Firm")}
    assert (frozenset((middle, one)), "rejected") in made
    assert (frozenset((one, two)), "approved") in made
    said = [e for e in history(engine, "Firm") if e.who == "Sam"]
    assert len(said) == len(found.apart_from) + len(found.joined)

    monkeypatch.setenv("ONBOARDKIT_DATABASE_URL", test_database_url)
    result = CliRunner().invoke(app, ["review", "split", alone, "--firm", "Firm"])
    assert result.exit_code == 1, result.output
    result = CliRunner().invoke(app, ["review", "split", one, "--firm", "Firm"])
    assert result.exit_code == 0 and "kept apart" in result.output, result.output
