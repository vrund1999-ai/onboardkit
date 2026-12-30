"""Every way of getting, or not getting, an answer, with a stand-in for the service (E18-S2)."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import anthropic
import httpx2
import pytest
from pydantic import BaseModel
from typer.testing import CliRunner

from onboardkit.assist import client as service
from onboardkit.assist.errors import (
    BadAnswerError,
    CutOffError,
    NoConnectionError,
    NoCredentialsError,
    RateLimitedError,
    RefusedError,
    ServiceError,
    ServiceFailedError,
)
from onboardkit.assist.payload import match_payload
from onboardkit.cli import app
from tests.conftest import REAL_CLIENT

SECRET = "sk-ant-api03-not-a-real-key"
POSTED = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")


class Answer(BaseModel):
    verdict: str
    confidence: float


def block(kind: str, text: str = "") -> SimpleNamespace:
    return SimpleNamespace(type=kind, text=text)


class Fake:
    """Answers every request the same way, and remembers what was asked."""

    def __init__(self, stop_reason: str = "end_turn", *blocks: Any, error: Any = None) -> None:
        self.asked: list[dict[str, Any]] = []
        self.response = SimpleNamespace(stop_reason=stop_reason, content=list(blocks))
        self.error = error
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))

    def _create(self, **request: Any) -> Any:
        self.asked.append(request)
        if self.error:
            raise self.error
        return self.response


def status(kind: type[anthropic.APIStatusError], code: int) -> anthropic.APIStatusError:
    request = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    response = httpx2.Response(code, request=request, headers={"request-id": "req_1"})
    return kind(f"echoing {SECRET}", response=response, body=None)


def payload() -> Any:
    return match_payload("person", {"first_name": ("Ann", "Anne")}, {})


GOOD = block("text", '{"verdict": "same", "confidence": 0.9}')


def test_a_good_answer_and_what_was_asked(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = Fake("end_turn", block("thinking"), GOOD)
    assert service.ask(payload(), Answer, "Judge.", fake) == Answer(verdict="same", confidence=0.9)
    (asked,) = fake.asked
    assert asked["model"] == "claude-opus-5-6"
    assert asked["output_config"]["effort"] == "medium"
    assert asked["output_config"]["format"]["schema"]["additionalProperties"] is False
    assert asked["fallbacks"] == "default" and asked["betas"] == [service.FALLBACK_BETA]
    assert '"first_name"' in asked["messages"][0]["content"]
    monkeypatch.setenv(service.MODEL_VARIABLE, "claude-sonnet-5-6")
    service.ask(payload(), Answer, "Judge.", fake)
    assert fake.asked[-1]["model"] == "claude-sonnet-5-6"


def test_after_a_fallback_only_the_later_text_counts() -> None:
    fake = Fake("end_turn", block("text", '{"verd'), block("fallback"), GOOD)
    assert service.ask(payload(), Answer, "Judge.", fake).verdict == "same"


@pytest.mark.parametrize(
    ("fake", "expected"),
    [
        (Fake("refusal"), RefusedError),
        (Fake("max_tokens", block("text", '{"verdict": "sa')), CutOffError),
        (Fake("schema_enforcement_failed", GOOD), BadAnswerError),
        (Fake("model_context_window_exceeded", GOOD), BadAnswerError),
        (Fake("end_turn", block("text", '{"verdict": "same"}')), BadAnswerError),
        (Fake("end_turn", block("text", "I think so")), BadAnswerError),
        (Fake("end_turn"), BadAnswerError),
        (Fake(error=anthropic.CredentialsError(f"bad {SECRET}")), NoCredentialsError),
        (Fake(error=TypeError("Could not resolve authentication method.")), NoCredentialsError),
        (Fake(error=status(anthropic.AuthenticationError, 401)), NoCredentialsError),
        (Fake(error=status(anthropic.RateLimitError, 429)), RateLimitedError),
        (Fake(error=status(anthropic.InternalServerError, 500)), ServiceFailedError),
        (Fake(error=anthropic.APIConnectionError(request=POSTED)), NoConnectionError),
        (Fake(error=anthropic.AnthropicError(f"odd {SECRET}")), ServiceFailedError),
    ],
)  # fmt: skip
def test_each_way_of_not_getting_an_answer(fake: Fake, expected: type[ServiceError]) -> None:
    with pytest.raises(expected) as found:
        service.ask(payload(), Answer, "Judge.", fake)
    assert SECRET not in str(found.value)
    assert found.value.__suppress_context__ or found.value.__context__ is None


def test_a_fault_of_this_program_is_not_hidden() -> None:
    with pytest.raises(KeyError):
        service.ask(payload(), Answer, "Judge.", Fake(error=KeyError("x")))


def test_only_payload_types_are_sent() -> None:
    fake = Fake("end_turn", GOOD)
    with pytest.raises(TypeError, match="payload types"):
        service.ask({"account": "MC143753"}, Answer, "Judge.", fake)  # type: ignore[arg-type]
    assert fake.asked == []


def test_ai_check_without_a_credential_explains_and_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_PROFILE"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(anthropic, "Anthropic", REAL_CLIENT)
    monkeypatch.setenv("ANTHROPIC_CONFIG_DIR", str(tmp_path))
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "http://127.0.0.1:9")  # nothing can be sent
    result = CliRunner().invoke(app, ["ai", "check"])
    assert result.exit_code == 1
    assert "ant auth login" in result.stderr and "ANTHROPIC_API_KEY" in result.stderr
    assert "Traceback" not in result.output
    assert result.exception is None or isinstance(result.exception, SystemExit)


def test_ai_check_says_the_model_when_it_works(monkeypatch: pytest.MonkeyPatch) -> None:
    ready = Fake("end_turn", block("text", '{"ready": true}'))
    monkeypatch.setattr(anthropic, "Anthropic", lambda: ready)
    result = CliRunner().invoke(app, ["ai", "check"])
    assert result.exit_code == 0, result.output
    assert "claude-opus-5-6" in result.output
