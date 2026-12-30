"""The one live path to the Claude API (E18-S2).

``ask`` sends a payload built by ``payload.py`` and returns an answer of the type asked for, or
raises one of the errors of ``errors.py``. The SDK finds the credential itself; nothing here
reads, prints or stores one.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any, Literal

import anthropic
from pydantic import BaseModel, ConfigDict, ValidationError

from onboardkit.assist.errors import (
    HOW_TO_SIGN_IN,
    BadAnswerError,
    CutOffError,
    NoConnectionError,
    NoCredentialsError,
    RateLimitedError,
    RefusedError,
    ServiceError,
    ServiceFailedError,
)
from onboardkit.assist.payload import ColumnsPayload, MatchPayload, Payload, to_json

DEFAULT_MODEL = "claude-opus-5-6"
MODEL_VARIABLE = "ONBOARDKIT_AI_MODEL"
EFFORT: Literal["medium"] = "medium"  # stated, so that a change of the API's default is not ours
MAX_TOKENS = 16_000
FALLBACK_BETA = "server-side-fallback-2026-07-01"


def model_name() -> str:
    return os.environ.get(MODEL_VARIABLE) or DEFAULT_MODEL


@dataclass(frozen=True)
class Reply[Answer: BaseModel]:
    """An answer with what the service said about the request."""

    answer: Answer
    request_id: str | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None


def ask[Answer: BaseModel](
    payload: Payload,
    answer_type: type[Answer],
    instructions: str,
    client: Any = None,
) -> Answer:
    """One question to the service.

    ``instructions`` is a step's fixed wording. Data goes only in ``payload``.
    """
    return send(payload, answer_type, instructions, client).answer


def send[Answer: BaseModel](
    payload: Payload,
    answer_type: type[Answer],
    instructions: str,
    client: Any = None,
) -> Reply[Answer]:
    """``ask``, keeping what an exchange record needs."""
    if not isinstance(payload, ColumnsPayload | MatchPayload):
        raise TypeError("only the payload types of assist/payload.py may be sent")
    try:
        client = client or anthropic.Anthropic()
        response = client.beta.messages.create(
            model=model_name(),
            max_tokens=MAX_TOKENS,
            system=instructions,
            messages=[{"role": "user", "content": to_json(payload)}],
            output_config={
                "effort": EFFORT,
                "format": {
                    "type": "json_schema",
                    "schema": anthropic.transform_schema(answer_type),
                },
            },
            # A request declined for policy reasons is retried on another model by the API.
            betas=[FALLBACK_BETA],
            fallbacks="default",
        )
    except Exception as error:
        raise _explained(error) from None
    usage = getattr(response, "usage", None)
    told = (
        getattr(response, "_request_id", None),
        getattr(usage, "input_tokens", None),
        getattr(usage, "output_tokens", None),
    )
    try:
        return Reply(_answer(response, answer_type), *told)
    except ServiceError as error:
        error.request_id, error.input_tokens, error.output_tokens = told
        raise


def _explained(error: Exception) -> Exception:
    """The service's failures as ours. Anything else is a fault of this program and stays one."""
    if isinstance(
        error,
        anthropic.CredentialsError
        | anthropic.WorkloadIdentityError
        | anthropic.AuthenticationError,
    ) or (isinstance(error, TypeError) and "authentication method" in str(error)):
        return NoCredentialsError(HOW_TO_SIGN_IN)
    if isinstance(error, anthropic.RateLimitError):
        return RateLimitedError("the service's rate limit was reached; try again later")
    if isinstance(error, anthropic.APIConnectionError):
        return NoConnectionError("the Claude API could not be reached; check the network")
    if isinstance(error, anthropic.APIStatusError):
        said = f" (request {error.request_id})" if error.request_id else ""
        return ServiceFailedError(f"the service answered with status {error.status_code}{said}")
    if isinstance(error, anthropic.AnthropicError):
        return ServiceFailedError(f"the request failed: {type(error).__name__}")
    return error


def _answer[Answer: BaseModel](response: Any, answer_type: type[Answer]) -> Answer:
    stopped = response.stop_reason
    if stopped == "refusal":
        raise RefusedError("the service declined to answer")
    if stopped == "max_tokens":
        raise CutOffError("the answer was cut off before it was complete")
    if stopped != "end_turn":
        raise BadAnswerError(f"no answer to use: the service stopped with {stopped!r}")
    blocks = list(response.content)
    # After a fallback, what counts is what the model that finished wrote.
    for place, block in enumerate(blocks):
        if block.type == "fallback":
            blocks = list(response.content)[place + 1 :]
    text = "".join(block.text for block in blocks if block.type == "text")
    try:
        return answer_type.model_validate_json(text)
    except ValidationError:
        raise BadAnswerError("the answer did not have the shape asked for") from None


class Ready(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ready: bool


# The tiny question of `ai check`: an empty payload, so nothing of any firm is in it.
NOTHING = MatchPayload(kind="person", texts=(), outcomes=())
CHECK_WORDING = "This is a connection test. Answer with ready set to true."


def check(client: Any = None) -> str:
    """One tiny question, to see that the service can be used. Returns the model asked."""
    answer = ask(NOTHING, Ready, CHECK_WORDING, client)
    if not answer.ready:
        raise ServiceError("the service answered, but not that it is ready")
    return model_name()
