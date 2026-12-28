"""What every converter returns."""

from __future__ import annotations

from typing import NamedTuple


class Result[T](NamedTuple):
    value: T | None
    flags: tuple[str, ...] = ()


UNREADABLE = "unreadable"


def empty[T]() -> Result[T]:
    """No text: no value, and nothing wrong."""
    return Result(None)


def unreadable[T]() -> Result[T]:
    return Result(None, (UNREADABLE,))
