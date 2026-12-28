"""Money and quantities as exact decimals."""

from __future__ import annotations

import re
from decimal import ROUND_HALF_EVEN, Decimal

from onboardkit.standardize.result import Result, empty, unreadable

APPROXIMATE = "approximate"
ROUNDED = "rounded"
_NUMBER = re.compile(r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?|\.\d+")


def _parse(text: str, places: int) -> Result[Decimal]:
    rest = text.strip()
    if not rest:
        return empty()
    flags: list[str] = []
    if rest.startswith("~"):
        rest = rest[1:].strip()
        flags.append(APPROXIMATE)
    negative = rest.startswith("(") and rest.endswith(")")
    if negative:
        rest = rest[1:-1].strip()
    if rest.startswith("-") and not negative:
        negative, rest = True, rest[1:].strip()
    rest = rest.removeprefix("$").strip()
    scale = Decimal(1)
    if rest[-1:] in ("k", "K"):
        scale, rest = Decimal(1000), rest[:-1]
    if not _NUMBER.fullmatch(rest):
        return unreadable()
    exact = Decimal(rest.replace(",", "")) * scale
    value = exact.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_EVEN)
    if value != exact:
        flags.append(ROUNDED)
    return Result(-value if negative and value else value, tuple(flags))


def parse_money(text: str) -> Result[Decimal]:
    return _parse(text, 2)


def parse_quantity(text: str) -> Result[Decimal]:
    return _parse(text, 6)
