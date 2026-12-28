"""Account types, statuses, roles and asset classes in one vocabulary."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import yaml

from onboardkit.standardize.result import Result, empty

UNKNOWN = "unknown_category"
IMPRECISE = "imprecise"
_FILE = Path(__file__).with_name("categories.yaml")


@lru_cache(maxsize=1)
def _lookup() -> dict[str, dict[str, str]]:
    table = yaml.safe_load(_FILE.read_text(encoding="utf-8"))
    return {
        kind: {text.lower(): word for word, texts in words.items() for text in texts}
        for kind, words in table.items()
    }


def category(kind: str, text: str) -> Result[str]:
    """``kind`` is a top-level name of ``categories.yaml``."""
    codes = _lookup()[kind]
    key = " ".join(text.split()).lower()
    if not key:
        return empty()
    if key not in codes:
        return Result(None, (UNKNOWN,))
    word = codes[key]
    return Result(word, (IMPRECISE,) if word == "ira" else ())
