"""Uncertain pairs are put to the service, and nothing but a note changes (E21-S1)."""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any

import pytest
from sqlalchemy import Engine, func, select
from typer.testing import CliRunner

from onboardkit.cli import app
from onboardkit.datagen.pipeline import DatasetResult
from onboardkit.ingest.submit import submit
from onboardkit.matching.judge import judge
from onboardkit.matching.store import listed, run_match
from onboardkit.model import tables as t
from onboardkit.standardize.apply import standardize
from tests.assist.test_client import block
from tests.mapping.test_mapping import engine

pytestmark = pytest.mark.db
__all__ = ["engine"]


class Service:
    """Says every pair is the same, and remembers what it was sent."""

    def __init__(self) -> None:
        self.sent: list[dict[str, Any]] = []
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))

    def _create(self, **request: Any) -> Any:
        self.sent.append(json.loads(request["messages"][0]["content"]))
        answer = {"answer": "same", "confidence": 0.8, "reason": "the names\nagree"}
        return SimpleNamespace(stop_reason="end_turn", content=[block("text", json.dumps(answer))])


def matched(engine: Engine, dataset: DatasetResult) -> int:
    number = submit(engine, dataset.path / "exports", "Firm")[0].id
    standardize(engine, "Firm", number)
    run_match(engine, "Firm", number)
    return number


def counted(engine: Engine, table: Any) -> int:
    with engine.connect() as connection:
        return int(connection.execute(select(func.count()).select_from(table)).scalar_one())


def test_each_uncertain_pair_gets_a_note_and_no_verdict_changes(
    engine: Engine, sample_dataset: DatasetResult, monkeypatch: pytest.MonkeyPatch
) -> None:
    number = matched(engine, sample_dataset)
    before = listed(engine, "Firm", number)
    uncertain = [p for p in before.pairs if p.verdict == "uncertain"]
    assert uncertain, "the sample should leave some pairs uncertain"

    monkeypatch.setenv("ONBOARDKIT_AI", "live")
    service = Service()
    first = judge(engine, "Firm", number, limit=1, client=service)
    assert (first.uncertain, first.suggested) == (len(uncertain), 1)
    rest = judge(engine, "Firm", number, limit=1000, client=service)
    assert rest.suggested == len(uncertain) - 1
    assert judge(engine, "Firm", number, client=service).uncertain == 0

    after = listed(engine, "Firm", number)
    noted = [p for p in after.pairs if p.note]
    assert [p.verdict for p in noted] == ["uncertain"] * len(uncertain)
    assert noted[0].note == "same 0.80: the names agree"
    assert [(p.verdict, p.same_group) for p in after.pairs] == [
        (p.verdict, p.same_group) for p in before.pairs
    ]
    sent = json.dumps(service.sent)
    assert not any(digit in sent for digit in "012345678")

    # Matching again replaces the candidates, and their notes with them.
    run_match(engine, "Firm", number)
    assert counted(engine, t.match_suggestion) == 0


def test_with_the_service_off_nothing_is_asked_and_the_command_finishes(
    engine: Engine,
    sample_dataset: DatasetResult,
    monkeypatch: pytest.MonkeyPatch,
    test_database_url: str,
) -> None:
    matched(engine, sample_dataset)
    monkeypatch.setenv("ONBOARDKIT_DATABASE_URL", test_database_url)
    monkeypatch.setenv("ONBOARDKIT_AI", "off")
    result = CliRunner().invoke(app, ["judge", "--firm", "Firm"])
    assert result.exit_code == 0, result.output
    assert "0 suggested" in result.output and "the AI service is off" in result.output
    assert counted(engine, t.match_suggestion) == 0 and counted(engine, t.ai_exchange) == 0
