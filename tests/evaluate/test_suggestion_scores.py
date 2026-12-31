"""The service's suggestions are scored from recordings (E24-S2)."""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from sqlalchemy import Engine

from onboardkit.db import migrate
from onboardkit.db.engine import make_engine
from onboardkit.evaluate.record import GUIDANCE, differences
from onboardkit.evaluate.suggestions import JUDGED_PAIRS, measure_suggestions
from tests.assist.test_client import block

pytestmark = pytest.mark.db
EXPECTED = Path(__file__).parent / "expected" / "suggestions.json"


@pytest.fixture
def engine(test_database_url: str) -> Iterator[Engine]:
    migrate.downgrade(test_database_url)
    migrate.upgrade(test_database_url)
    opened = make_engine(test_database_url)
    try:
        yield opened
    finally:
        opened.dispose()
        migrate.downgrade(test_database_url)


class StandIn:
    """Leaves every column out and calls every pair the same, always as sure."""

    def __init__(self) -> None:
        self.asked = 0
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))

    def _create(self, **request: Any) -> Any:
        self.asked += 1
        sent = json.loads(request["messages"][0]["content"])
        if "columns" in sent:
            layout = "crm_contacts" if "crm_contacts" in request["system"] else None
            if layout is None:
                custodian = "custodian_accounts" in request["system"]
                layout = "custodian_accounts" if custodian else "book_of_business"
            answer: dict[str, Any] = {
                "layout": layout,
                "columns": [
                    {"position": c["position"], "column": None, "confidence": 0.8, "reason": "no"}
                    for c in sent["columns"]
                ],
            }
        else:
            answer = {"answer": "same", "confidence": 0.7, "reason": "stand-in"}
        return SimpleNamespace(stop_reason="end_turn", content=[block("text", json.dumps(answer))])


def test_what_was_recorded_scores_the_same_when_replayed(
    engine: Engine,
    test_database_url: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ONBOARDKIT_AI_RECORDINGS", str(tmp_path / "recordings"))
    monkeypatch.setenv("ONBOARDKIT_AI", "record")
    service = StandIn()
    recorded = measure_suggestions(engine, tmp_path / "first", service)
    assert service.asked == 10 + JUDGED_PAIRS

    # A column left out is right only where it means nothing to the model.
    for level in ("believable", "unclear"):
        counted = recorded["columns"][level]["0.80"]
        assert counted["right"] > 0 and counted["wrong"] > counted["right"]
    pairs = [
        by_confidence["0.70"]
        for level, by_confidence in recorded["pairs"].items()
        if level != "not judged"
    ]
    judged = sum(sum(found.values()) for found in pairs)
    assert judged + recorded["pairs"].get("not judged", {}).get("pairs", 0) == JUDGED_PAIRS

    migrate.downgrade(test_database_url)
    migrate.upgrade(test_database_url)
    monkeypatch.setenv("ONBOARDKIT_AI", "replay")
    replayed = measure_suggestions(engine, tmp_path / "second")
    assert differences(recorded, replayed) == []


def test_the_recorded_suggestion_scores_are_what_the_answers_give(
    engine: Engine, tmp_path: Path
) -> None:
    if not EXPECTED.is_file():
        pytest.skip("no answers are recorded yet; see scripts/record_ai_answers.py")
    recorded = json.loads(EXPECTED.read_text(encoding="utf-8"))
    changed = differences(recorded, measure_suggestions(engine, tmp_path))
    assert not changed, "\n".join([*changed, GUIDANCE])
