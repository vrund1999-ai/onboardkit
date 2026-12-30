"""Exchanges are kept, recorded and replayed, and nothing is asked unless chosen (E18-S3)."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import anthropic
import httpx2
import pytest
from sqlalchemy import Engine, insert, select
from typer.testing import CliRunner

from onboardkit.assist.payload import match_payload
from onboardkit.assist.record import MissingRecordingError, Suggestion, suggest
from onboardkit.cli import app
from onboardkit.db import migrate
from onboardkit.db.engine import make_engine
from onboardkit.ingest.files import SubmissionError
from onboardkit.model import tables as t
from tests.assist.test_client import GOOD, Answer, Fake, block

pytestmark = pytest.mark.db


@pytest.fixture
def engine(test_database_url: str, monkeypatch: pytest.MonkeyPatch) -> Iterator[Engine]:
    monkeypatch.setenv("ONBOARDKIT_DATABASE_URL", test_database_url)
    migrate.upgrade(test_database_url)
    opened = make_engine(test_database_url)
    try:
        with opened.begin() as connection:
            connection.execute(insert(t.firm), [{"name": "First"}, {"name": "Second"}])
        yield opened
    finally:
        opened.dispose()
        migrate.downgrade(test_database_url)


@pytest.fixture
def recordings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("ONBOARDKIT_AI_RECORDINGS", str(tmp_path))
    return tmp_path


def ask(
    engine: Engine, firm: str = "First", client: Any = None, name: str = "Ann"
) -> Suggestion[Answer]:
    payload = match_payload("person", {"first_name": (name, "Anne")}, {})
    return suggest(engine, firm, payload, Answer, "Judge.", client)


def stored(engine: Engine) -> list[Any]:
    with engine.connect() as connection:
        return list(connection.execute(select(t.ai_exchange).order_by(t.ai_exchange.c.id)))


def answered() -> Fake:
    fake = Fake("end_turn", GOOD)
    fake.response.usage = SimpleNamespace(input_tokens=11, output_tokens=7)
    fake.response._request_id = "req_7"
    return fake


def test_record_then_replay_gives_the_same_answer_without_the_service(
    engine: Engine, recordings: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ONBOARDKIT_AI", "record")
    first = ask(engine, client=answered())
    (written,) = recordings.glob("*.json")
    assert "header" not in written.read_text(encoding="utf-8").casefold()

    monkeypatch.setenv("ONBOARDKIT_AI", "replay")
    unreachable = Fake(error=AssertionError("replay must not ask"))
    assert ask(engine, "Second", unreachable) == first
    assert unreachable.asked == [] and first.answer is not None

    one, two = stored(engine)
    assert (one.mode, two.mode) == ("record", "replay")
    assert one.firm_id != two.firm_id
    for row in (one, two):
        assert row.outcome == "answered" and row.model == "claude-opus-5-6"
        assert (row.api_request, row.input_tokens, row.output_tokens) == ("req_7", 11, 7)
        assert row.request["payload"]["texts"][0]["left"] == "Ann"
        assert row.answer == {"verdict": "same", "confidence": 0.9}
        assert row.created_at


def test_a_request_without_a_recording_fails_and_asks_nothing(
    engine: Engine, recordings: Path
) -> None:
    unasked = Fake("end_turn", GOOD)
    with pytest.raises(MissingRecordingError, match=r"claude-opus-5-6.*Judge\."):
        ask(engine, client=unasked)
    assert unasked.asked == [] and stored(engine) == []


def test_off_asks_nothing_and_stores_nothing(
    engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    for chosen in ("off", ""):
        monkeypatch.setenv("ONBOARDKIT_AI", chosen)
        said = ask(engine, client=Fake(error=AssertionError("off must not ask")))
        assert said.answer is None and "off" in said.why_not
    assert stored(engine) == []


def test_a_failure_is_no_suggestion_and_is_kept(
    engine: Engine, recordings: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ONBOARDKIT_AI", "record")
    offline = Fake(error=anthropic.APIConnectionError(request=httpx2.Request("POST", "https://x")))
    assert "could not be reached" in ask(engine, client=offline).why_not
    assert list(recordings.iterdir()) == []  # nothing the model did
    declined = ask(engine, client=Fake("refusal", block("text", "")), name="Bo")
    assert "declined" in declined.why_not and len(list(recordings.iterdir())) == 1
    assert [row.outcome for row in stored(engine)] == ["no_connection", "refused"]
    monkeypatch.setenv("ONBOARDKIT_AI", "replay")
    assert ask(engine, name="Bo") == declined


def test_an_unknown_firm_is_refused_before_anything_is_asked(
    engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ONBOARDKIT_AI", "live")
    unasked = Fake("end_turn", GOOD)
    with pytest.raises(SubmissionError):
        ask(engine, "Nobody", unasked)
    assert unasked.asked == []


def test_the_command_finishes_without_a_suggestion(
    engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    runner = CliRunner()
    monkeypatch.setenv("ONBOARDKIT_AI", "off")
    result = runner.invoke(app, ["ai", "check", "--firm", "First"])
    assert result.exit_code == 0 and "no suggestion was made" in result.output

    monkeypatch.setenv("ONBOARDKIT_AI", "live")
    monkeypatch.setattr(
        anthropic, "Anthropic", lambda: Fake(error=anthropic.CredentialsError("none"))
    )
    result = runner.invoke(app, ["ai", "check", "--firm", "First"])
    assert result.exit_code == 0
    assert "no suggestion was made: no working credential" in result.output

    monkeypatch.setenv("ONBOARDKIT_AI", "sometimes")
    result = runner.invoke(app, ["ai", "check", "--firm", "First"])
    assert result.exit_code == 1 and "takes one of off, live, record, replay" in result.stderr


def test_the_suite_cannot_open_a_live_client() -> None:
    with pytest.raises(AssertionError, match="live client"):
        anthropic.Anthropic()
