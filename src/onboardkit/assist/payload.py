"""What may be sent to the AI service, decided in one place (E18-S1).

Every request is made of the types below. They refuse, when they are built, anything the rule in
``docs/ai-service.md`` does not allow: there is no other way to put data into a request.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Iterable, Mapping
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, field_validator

MAX_SAMPLES = 5
MAX_LENGTH = 80
# A header keeps the numbers that are part of its name ("Owner 1"), not anything long enough to be
# an identifier, as when a data row is mistaken for the header.
_LONG_NUMBER = re.compile(r"\d{4,}")

TextName = Literal[
    "first_name", "last_name", "suffix", "household_name", "email", "street", "city", "state"
]
OutcomeName = Literal["date_of_birth", "phone", "tax_id", "postal_code", "account", "household"]


def mask(text: str) -> str:
    """``text`` with every digit replaced by 9, so that its shape is kept and its value is not."""
    return "".join("9" if character.isdigit() else character for character in text)


def mask_header(header: str) -> str:
    return _LONG_NUMBER.sub(lambda found: "9" * len(found[0]), header.strip())[:MAX_LENGTH]


def _cleared(text: str) -> str:
    return mask(text.strip())[:MAX_LENGTH]


def _require_cleared(text: str) -> str:
    if text != mask(text):
        raise ValueError("a value to be sent holds digits that are not masked")
    if len(text) > MAX_LENGTH:
        raise ValueError(f"a value to be sent is longer than {MAX_LENGTH} characters")
    return text


class _Sent(BaseModel):
    # hide_input_in_errors: a refused value must not turn up in a log through the error.
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)


class ColumnSamples(_Sent):
    """One column of a file: where it is, what it is called, and what its values look like."""

    position: int
    header: str
    samples: tuple[str, ...]

    @field_validator("header")
    @classmethod
    def _header(cls, header: str) -> str:
        if header != mask_header(header):
            raise ValueError("a header to be sent holds a long number or is too long")
        return header

    @field_validator("samples")
    @classmethod
    def _samples(cls, samples: tuple[str, ...]) -> tuple[str, ...]:
        if len(samples) > MAX_SAMPLES:
            raise ValueError(f"at most {MAX_SAMPLES} samples of a column are sent")
        return tuple(_require_cleared(sample) for sample in samples)


class ColumnsPayload(_Sent):
    """The columns of one table, to be told what they mean."""

    columns: tuple[ColumnSamples, ...]


class Outcome(StrEnum):
    """How two values compare. Numbers and dates are compared in code and only this is sent."""

    SAME = "same"
    DIFFERENT = "different"
    MISSING = "missing"  # on at least one side


class TextFact(_Sent):
    """A fact in words, as each of the two records states it."""

    fact: TextName
    left: str | None
    right: str | None

    @field_validator("left", "right")
    @classmethod
    def _value(cls, value: str | None) -> str | None:
        return None if value is None else _require_cleared(value)


class OutcomeFact(_Sent):
    """A fact whose values are never sent."""

    fact: OutcomeName
    outcome: Outcome


class MatchPayload(_Sent):
    """Two records that may be the same person or household, to be judged."""

    kind: Literal["person", "household"]
    texts: tuple[TextFact, ...]
    outcomes: tuple[OutcomeFact, ...]


Payload = ColumnsPayload | MatchPayload


def column_samples(position: int, header: str, values: Iterable[str]) -> ColumnSamples:
    """Up to ``MAX_SAMPLES`` different shapes of a column's values.

    Which ones are taken depends only on the values themselves, not on the order of the rows.
    """
    shapes = {shape for value in values if (shape := _cleared(value))}
    chosen = sorted(shapes, key=lambda shape: hashlib.sha256(shape.encode()).digest())
    return ColumnSamples(
        position=position,
        header=mask_header(header),
        samples=tuple(sorted(chosen[:MAX_SAMPLES])),
    )


def match_payload(
    kind: Literal["person", "household"],
    texts: Mapping[TextName, tuple[str | None, str | None]],
    outcomes: Mapping[OutcomeName, Outcome],
) -> MatchPayload:
    """The facts of two records, with their digits masked and in a set order."""
    return MatchPayload(
        kind=kind,
        texts=tuple(
            TextFact(
                fact=name,
                left=_cleared(left) if left else None,
                right=_cleared(right) if right else None,
            )
            for name, (left, right) in sorted(texts.items())
        ),
        outcomes=tuple(OutcomeFact(fact=name, outcome=o) for name, o in sorted(outcomes.items())),
    )


def to_json(payload: Payload) -> str:
    """The payload as it is sent: the same input always gives the same text."""
    return json.dumps(
        payload.model_dump(mode="json"), ensure_ascii=False, sort_keys=True, separators=(",", ":")
    )
