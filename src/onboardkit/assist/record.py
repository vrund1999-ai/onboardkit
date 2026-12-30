"""Ask as a step does: off unless chosen, every exchange kept, and replayable (E18-S3).

``ONBOARDKIT_AI`` says what happens: ``off`` (the default) asks nothing; ``live`` asks the
service; ``record`` asks and writes the exchange to the recordings folder; ``replay`` answers
only from that folder, and never turns to the service.
"""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import anthropic
from pydantic import BaseModel, ValidationError
from sqlalchemy import Engine, insert

from onboardkit.assist.client import CHECK_WORDING, NOTHING, Ready, model_name, send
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
from onboardkit.assist.payload import Payload
from onboardkit.ingest.submit import firm_of
from onboardkit.model import tables as t

MODE_VARIABLE = "ONBOARDKIT_AI"
RECORDINGS_VARIABLE = "ONBOARDKIT_AI_RECORDINGS"
RECORDINGS = Path("tests/assist/recordings")
MODES = ("off", "live", "record", "replay")
ANSWERED = "answered"
OUTCOMES: dict[type[ServiceError], str] = {
    NoCredentialsError: "no_credentials",
    NoConnectionError: "no_connection",
    RateLimitedError: "rate_limited",
    RefusedError: "refused",
    CutOffError: "cut_off",
    BadAnswerError: "bad_answer",
    ServiceFailedError: "failed",
}
# What the model itself did is worth replaying; a missing network or credential is not.
OF_THE_MODEL = (RefusedError, CutOffError, BadAnswerError)


class UnknownModeError(ServiceError):
    pass


class MissingRecordingError(Exception):
    """Replay was asked for something never recorded. This is a fault to fix, not an outcome."""


@dataclass(frozen=True)
class Suggestion[Answer: BaseModel]:
    """An answer, or why there is none. Manual work carries on either way."""

    answer: Answer | None
    why_not: str = ""


def mode() -> str:
    chosen = os.environ.get(MODE_VARIABLE) or "off"
    if chosen not in MODES:
        raise UnknownModeError(f"{MODE_VARIABLE} takes one of {', '.join(MODES)}, not {chosen!r}")
    return chosen


def recordings_folder() -> Path:
    return Path(os.environ.get(RECORDINGS_VARIABLE) or RECORDINGS)


def request_of(payload: Payload, answer_type: type[BaseModel], instructions: str) -> dict[str, Any]:
    """Everything that decides an answer, and all that is kept of what was asked."""
    return {
        "model": model_name(),
        "instructions": instructions,
        "schema": anthropic.transform_schema(answer_type),
        "payload": payload.model_dump(mode="json"),
    }


def request_key(request: dict[str, Any]) -> str:
    canonical = json.dumps(request, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class _Exchange:
    outcome: str
    answer: dict[str, Any] | None = None
    error: str | None = None
    api_request: str | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None


def suggest[Answer: BaseModel](
    engine: Engine,
    firm: str,
    payload: Payload,
    answer_type: type[Answer],
    instructions: str,
    client: Any = None,
) -> Suggestion[Answer]:
    """One question of a step, for one firm.

    The exchange is stored in a transaction of its own: what was spent is kept even if the
    caller's work is not.
    """
    chosen = mode()
    if chosen == "off":
        return Suggestion(None, f"the AI service is off; set {MODE_VARIABLE} to use it")
    with engine.connect() as connection:
        firm_id = firm_of(connection, firm)
    request = request_of(payload, answer_type, instructions)
    if chosen == "replay":
        exchange = _replayed(request)
    else:
        exchange = _asked(payload, answer_type, instructions, client)
        if chosen == "record" and _worth_keeping(exchange):
            _write(request, exchange)
    with engine.begin() as connection:
        connection.execute(
            insert(t.ai_exchange).values(
                firm_id=firm_id,
                mode=chosen,
                model=request["model"],
                request=request,
                **exchange.__dict__,
            )
        )
    if exchange.answer is None:
        return Suggestion(None, exchange.error or exchange.outcome)
    try:
        return Suggestion(answer_type.model_validate(exchange.answer))
    except ValidationError:
        return Suggestion(None, "the answer did not have the shape asked for")


def check(engine: Engine, firm: str) -> Suggestion[Ready]:
    """The question of `ai check`, asked the way a step asks."""
    return suggest(engine, firm, NOTHING, Ready, CHECK_WORDING)


def _asked[Answer: BaseModel](
    payload: Payload, answer_type: type[Answer], instructions: str, client: Any
) -> _Exchange:
    try:
        reply = send(payload, answer_type, instructions, client)
    except ServiceError as error:
        return _Exchange(
            OUTCOMES[type(error)],
            error=str(error),
            api_request=error.request_id,
            input_tokens=error.input_tokens,
            output_tokens=error.output_tokens,
        )
    return _Exchange(
        ANSWERED,
        answer=reply.answer.model_dump(mode="json"),
        api_request=reply.request_id,
        input_tokens=reply.input_tokens,
        output_tokens=reply.output_tokens,
    )


def _worth_keeping(exchange: _Exchange) -> bool:
    kept = {ANSWERED, *(OUTCOMES[kind] for kind in OF_THE_MODEL)}
    return exchange.outcome in kept


def _write(request: dict[str, Any], exchange: _Exchange) -> None:
    folder = recordings_folder()
    folder.mkdir(parents=True, exist_ok=True)
    recorded = {"request": request, **{k: v for k, v in exchange.__dict__.items() if v is not None}}
    text = json.dumps(recorded, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    (folder / f"{request_key(request)}.json").write_text(text, encoding="utf-8", newline="\n")


def _replayed(request: dict[str, Any]) -> _Exchange:
    path = recordings_folder() / f"{request_key(request)}.json"
    if not path.is_file():
        raise MissingRecordingError(
            f"no recording for this request to {request['model']}: {path} does not exist. "
            f"Instructions: {request['instructions'][:80]!r}. Record it with "
            f"{MODE_VARIABLE}=record, which asks the service and is billed."
        )
    recorded = json.loads(path.read_text(encoding="utf-8"))
    recorded.pop("request")
    return _Exchange(**recorded)
