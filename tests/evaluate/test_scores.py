"""The recorded scores are what the code does, and the clean one is perfect (E16-S3)."""

import copy
import json
from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy import Engine

from onboardkit.datagen import GENERATOR_VERSION
from onboardkit.db import migrate
from onboardkit.db.engine import make_engine
from onboardkit.evaluate.record import (
    GUIDANCE,
    SCORED_DATASETS,
    Score,
    differences,
    measure,
    page,
)

EXPECTED = Path(__file__).parent / "expected" / "scores.json"
PAGE = Path(__file__).resolve().parents[2] / "docs" / "scores.md"


def recorded() -> dict[str, Score]:
    versions = json.loads(EXPECTED.read_text(encoding="utf-8"))
    assert GENERATOR_VERSION in versions, f"no scores for {GENERATOR_VERSION}. {GUIDANCE}"
    return dict(versions[GENERATOR_VERSION])


@pytest.fixture
def engine(test_database_url: str) -> Iterator[Engine]:
    migrate.upgrade(test_database_url)
    opened = make_engine(test_database_url)
    try:
        yield opened
    finally:
        opened.dispose()
        migrate.downgrade(test_database_url)


@pytest.mark.db
@pytest.mark.parametrize(
    "name",
    [pytest.param(n, marks=pytest.mark.slow) if n == "demo" else n for n in SCORED_DATASETS],
)
def test_the_score_is_the_recorded_one(engine: Engine, tmp_path: Path, name: str) -> None:
    changed = differences(recorded()[name], measure(engine, name, tmp_path))
    assert not changed, "\n".join([*changed, GUIDANCE])


def test_every_dataset_has_a_record() -> None:
    assert set(recorded()) == set(SCORED_DATASETS)


def test_the_clean_score_is_perfect() -> None:
    clean = recorded()["clean"]
    assert clean["rows"]["lost"] == clean["rows"]["unknown"] == 0
    assert clean["lineage"]["misplaced"] == clean["lineage"]["uncited"] == 0
    values = dict(clean["values"])
    assert values.pop("correct") > 3000
    assert set(values.values()) == {0}


def test_a_changed_count_is_named() -> None:
    before = recorded()["demo"]
    after = copy.deepcopy(before)
    assert differences(before, after) == []
    column = "crm/crm_contacts.csv, email"
    count = after["columns"][column]["correct"]
    after["columns"][column]["correct"] = count - 1
    after["columns"][column]["wrong"] = 1
    assert differences(before, after) == [
        f"columns > {column} > correct: recorded {count}, now {count - 1}",
        f"columns > {column} > wrong: recorded 0, now 1",
    ]
    del after["columns"][column]
    assert f"columns > {column} > correct: recorded {count}, now None" in differences(before, after)


def test_the_page_shows_the_recorded_scores() -> None:
    assert PAGE.read_text(encoding="utf-8") == page(recorded(), GENERATOR_VERSION), GUIDANCE
