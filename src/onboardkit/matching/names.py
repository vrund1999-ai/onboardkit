"""How two names compare, without nicknames or other judgment (those are E21)."""

from __future__ import annotations

from enum import StrEnum


class Like(StrEnum):
    SAME = "same"
    INITIAL = "initial"  # one is the first letter of the other
    NEAR = "near"  # one typing slip apart, or one part of a double surname
    DIFFERENT = "different"


def plain(word: str) -> str:
    """Letters and digits only, in one case."""
    return "".join(c for c in word.casefold() if c.isalnum())


def _one_slip(a: str, b: str) -> bool:
    """One letter added, dropped or changed, or two neighbours swapped."""
    if abs(len(a) - len(b)) > 1:
        return False
    start = 0
    while start < min(len(a), len(b)) and a[start] == b[start]:
        start += 1
    if len(a) == len(b):
        swapped = a[start : start + 2] == b[start : start + 2][::-1]
        return a[start + 1 :] == b[start + 1 :] or (swapped and a[start + 2 :] == b[start + 2 :])
    shorter, longer = sorted((a, b), key=len)
    return shorter[start:] == longer[start + 1 :]


def compare(left: str, right: str) -> Like:
    a, b = plain(left), plain(right)
    if a == b:
        return Like.SAME
    if a and b and min(len(a), len(b)) == 1 and a[0] == b[0]:
        return Like.INITIAL
    parts = [{plain(p) for p in word.split("-")} for word in (left, right)]
    if (len(parts[0]) > 1 and b in parts[0]) or (len(parts[1]) > 1 and a in parts[1]):
        return Like.NEAR
    if min(len(a), len(b)) >= 4 and _one_slip(a, b):
        return Like.NEAR
    return Like.DIFFERENT
