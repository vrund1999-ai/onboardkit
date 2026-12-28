"""Account numbers and the sources' own keys in one form."""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import NamedTuple

from onboardkit.standardize.result import Result, empty, unreadable

PADDED = "padded"
_ACCOUNT = re.compile(r"([A-Z]*)(\d+)")


class AccountShape(NamedTuple):
    prefix: str
    digits: int


def _split(text: str) -> re.Match[str] | None:
    return _ACCOUNT.fullmatch(re.sub(r"[\s-]", "", text).upper())


def account_shape(custodian_numbers: Iterable[str]) -> AccountShape | None:
    """The custodian's format: its one prefix, and the longest digit count.

    The longest, because some of the custodian's own numbers may have lost leading zeros.
    """
    found = [match for number in custodian_numbers if (match := _split(number))]
    if len({match[1] for match in found}) != 1:
        return None
    return AccountShape(found[0][1], max(len(match[2]) for match in found))


def account_number(text: str, shape: AccountShape | None) -> Result[str]:
    """Without spaces and hyphens, upper case; padded only when ``shape`` shows zeros are gone."""
    if not text.strip():
        return empty()
    match = _split(text)
    if not match:
        return unreadable()
    prefix, digits = match[1], match[2]
    if shape and prefix == shape.prefix and len(digits) < shape.digits:
        return Result(prefix + digits.zfill(shape.digits), (PADDED,))
    return Result(prefix + digits)


def source_key(text: str) -> Result[str]:
    """A contact or household id."""
    key = text.strip().upper()
    return Result(key) if key else empty()
