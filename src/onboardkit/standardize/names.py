"""Names in consistent parts and casing. Spelling is never corrected: that is matching (M2)."""

from __future__ import annotations

import re
from typing import NamedTuple

from onboardkit.standardize.result import Result, empty, unreadable

RECASED = "recased"
ORDER_ASSUMED = "order_assumed"
SUFFIXES = {"jr": "Jr.", "sr": "Sr.", "ii": "II", "iii": "III", "iv": "IV"}


class Name(NamedTuple):
    first: str
    middle: str | None
    last: str
    suffix: str | None


def _tidy(text: str) -> str:
    """Single spaces, and no stray full stop unless it ends an initial or a suffix."""
    words = " ".join(text.split())
    last = words.rsplit(" ", 1)[-1].rstrip(".")
    if words.endswith(".") and len(last) > 1 and last.lower() not in SUFFIXES:
        words = words.rstrip(". ")
    return words


def clean_name(text: str) -> Result[str]:
    """A name or household name. Case changes only when the whole value is one case."""
    value = _tidy(text)
    if not value:
        return empty()
    if not (value.isupper() or value.islower()):
        return Result(value)
    # Capitalize after the start, a space, a hyphen or an apostrophe.
    recased = re.sub(r"(?:^|(?<=[ '\-]))\w", lambda m: m[0].upper(), value.lower())
    unsure = recased != value and re.search(r"\bMc\w", recased)
    return Result(recased, (RECASED,) if unsure else ())


def name_suffix(text: str) -> Result[str]:
    value = " ".join(text.split())
    if not value:
        return empty()
    known = SUFFIXES.get(value.rstrip(".").lower())
    return Result(known) if known else Result(value, ("unknown_suffix",))


def full_name(text: str) -> Result[Name]:
    """``LAST, FIRST M SUFFIX``, or ``FIRST M LAST SUFFIX`` (flagged: the order is assumed)."""
    value = " ".join(text.split())
    if not value:
        return empty()
    last, comma, given = value.partition(",")
    words = given.split() if comma else value.split()
    suffix = None
    if len(words) > 1 and words[-1].rstrip(".").lower() in SUFFIXES:
        suffix = SUFFIXES[words.pop().rstrip(".").lower()]
    flags: list[str] = []
    if not comma:
        if len(words) < 2:
            return unreadable()
        last = words.pop()
        flags.append(ORDER_ASSUMED)
    if not words or not last.strip():
        return unreadable()
    parts = [clean_name(words[0]), clean_name(" ".join(words[1:])), clean_name(last)]
    flags += [flag for part in parts for flag in part.flags if flag not in flags]
    first, middle, family = (part.value for part in parts)
    assert first and family
    return Result(Name(first, middle, family, suffix), tuple(flags))
