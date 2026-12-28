"""Dates in the forms the sources write them. No function here reads the clock."""

from __future__ import annotations

import re
from datetime import date

from onboardkit.standardize.result import Result, empty, unreadable

AMBIGUOUS = "ambiguous_date"
DAY_FIRST = "day_first"
TWO_DIGIT_YEAR = "two_digit_year"
MAX_AGE = 105  # a 19yy reading older than this is not considered

_MONTHS = (
    "january",
    "february",
    "march",
    "april",
    "may",
    "june",
    "july",
    "august",
    "september",
    "october",
    "november",
    "december",
)
_ISO = re.compile(r"(\d{4})-?(\d{2})-?(\d{2})")
_SLASH = re.compile(r"(\d{1,2})/(\d{1,2})/(\d{4}|\d{2})")
_DOTS = re.compile(r"(\d{1,2})\.(\d{1,2})\.(\d{4})")
_DAY_MONTH = re.compile(r"(\d{1,2}) ([A-Za-z]+)\.? (\d{4})")
_MONTH_DAY = re.compile(r"([A-Za-z]+)\.? (\d{1,2}), ?(\d{4})")


def _date(year: int, month: int, day: int, flags: tuple[str, ...] = ()) -> Result[date]:
    try:
        return Result(date(year, month, day), flags)
    except ValueError:
        return unreadable()


def _month(name: str) -> int | None:
    name = name.lower()
    for number, month in enumerate(_MONTHS, 1):
        if name in (month, month[:3]):
            return number
    return None


def parse_date(text: str, reference: date) -> Result[date]:
    """``reference`` is the file's report date; it settles two-digit years."""
    text = " ".join(text.split())
    if not text:
        return empty()
    # The hyphens of an ISO date are both there or both absent.
    if (found := _ISO.fullmatch(text)) and text.count("-") in (0, 2):
        return _date(int(found[1]), int(found[2]), int(found[3]))
    if found := _SLASH.fullmatch(text):
        return _numeric(int(found[1]), int(found[2]), found[3], reference, month_first=True)
    if found := _DOTS.fullmatch(text):
        return _numeric(int(found[1]), int(found[2]), found[3], reference, month_first=False)
    if (found := _DAY_MONTH.fullmatch(text)) and (month := _month(found[2])):
        return _date(int(found[3]), month, int(found[1]))
    if (found := _MONTH_DAY.fullmatch(text)) and (month := _month(found[1])):
        return _date(int(found[3]), month, int(found[2]))
    return unreadable()


def _numeric(
    first: int, second: int, year_text: str, reference: date, *, month_first: bool
) -> Result[date]:
    month, day = (first, second) if month_first else (second, first)
    flags: list[str] = []
    if first <= 12 and second <= 12 and first != second:
        flags.append(AMBIGUOUS)
    elif month_first and month > 12:
        month, day = day, month
        flags.append(DAY_FIRST)
    year = int(year_text)
    if len(year_text) == 2:
        year += 2000
        try:
            future = date(year, month, day) > reference
        except ValueError:
            return unreadable()
        if future:
            year -= 100
        elif reference.year - (year - 100) <= MAX_AGE:
            flags.append(TWO_DIGIT_YEAR)
    return _date(year, month, day, tuple(flags))
