"""Split a hand-written household name into the people it names.

A household text is split only when it has one of the shapes below; anything else is left whole,
because an invented person is worse than a missing one.

* ``Last, First`` and ``Last, First & First`` (the second may add its own surname);
* ``First Last`` and ``First & First Last``, the comma forgotten and the surname moved to the end.
"""

from __future__ import annotations

from typing import NamedTuple

from onboardkit.standardize.names import ORDER_ASSUMED, SUFFIXES


class Adult(NamedTuple):
    first: str
    middle: str | None
    last: str
    suffix: str | None


class Split(NamedTuple):
    adults: tuple[Adult, ...]  # empty when the text is kept whole
    flags: tuple[str, ...] = ()


UNSPLIT = "unsplit_household"
_WHOLE = Split((), (UNSPLIT,))


def _words(text: str) -> tuple[list[str], str | None]:
    """The words of one person's part, and a trailing suffix taken off them."""
    words = text.split()
    if len(words) > 1 and words[-1].rstrip(".").lower() in SUFFIXES:
        return words[:-1], SUFFIXES[words[-1].rstrip(".").lower()]
    return words, None


def _initial(word: str) -> bool:
    return len(word.rstrip(".")) == 1


def _adult(words: list[str], suffix: str | None, surname: str) -> Adult | None:
    """``First``, ``First M.``, ``First Surname`` or ``First M. Surname``."""
    if not 1 <= len(words) <= 3:
        return None
    first, rest = words[0], words[1:]
    middle = rest.pop(0) if rest and _initial(rest[0]) else None
    if len(rest) > 1 or (rest and _initial(rest[0])):
        return None
    return Adult(first, middle, rest[0] if rest else surname, suffix)


def split_household(text: str) -> Split:
    value = " ".join(text.split())
    if not value or any(c.isdigit() or c in "/;()" for c in value) or value.count(",") > 1:
        return _WHOLE
    last, comma, given = value.partition(",")
    flags: tuple[str, ...] = ()
    if comma:
        surname, parts = last.strip(), given.split("&")
    else:
        parts = value.split("&")
        words, suffix = _words(parts[-1])
        if len(words) < 2:
            return _WHOLE
        surname, flags = words[-1], (ORDER_ASSUMED,)
        parts[-1] = " ".join(words[:-1] + ([suffix] if suffix else []))
    if not surname or len(parts) > 2:
        return _WHOLE
    adults = []
    for part in parts:
        words, suffix = _words(part)
        adult = _adult(words, suffix, surname)
        if adult is None:
            return _WHOLE
        adults.append(adult)
    # Without a comma a lone person is a first name and the surname, nothing more.
    if not comma and len(parts) == 1 and adults[0].last != surname:
        return _WHOLE
    return Split(tuple(adults), flags)
