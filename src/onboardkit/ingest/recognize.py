"""Say which source a file comes from, from what is in it."""

from __future__ import annotations

from functools import cache
from pathlib import Path
from typing import NamedTuple

import yaml
from pydantic import BaseModel, ConfigDict, Field

from onboardkit.ingest.read import read_rows
from onboardkit.model.tables import SOURCE_KINDS

LAYOUTS_PATH = Path(__file__).with_name("layouts.yaml")
HEADER_SEARCH_ROWS = 10


class Layout(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str
    source: str
    headers: frozenset[str] = Field(min_length=1)
    fill_down: tuple[str, ...] = ()  # columns written once at the top of a block
    trailer: str | None = None  # the text a trailer line starts with
    ignored_sheets: dict[str, str] = Field(default_factory=dict)  # sheet name to reason


class Recognition(NamedTuple):
    source: str | None
    layout: str | None
    reason: str  # why nothing was recognized, otherwise empty


@cache
def load_layouts(path: Path = LAYOUTS_PATH) -> tuple[Layout, ...]:
    with path.open(encoding="utf-8") as handle:
        layouts = tuple(Layout.model_validate(e) for e in yaml.safe_load(handle)["layouts"])
    unknown = sorted({layout.source for layout in layouts} - set(SOURCE_KINDS))
    if unknown:
        raise ValueError(f"unknown source kinds in {path.name}: {unknown}")
    return layouts


def layout_named(name: str) -> Layout:
    return next(layout for layout in load_layouts() if layout.name == name)


def recognize(path: Path) -> Recognition:
    """The source and layout of ``path``. Raises ``UnreadableFileError`` if it cannot be read."""
    found: dict[str, str] = {}
    for row in read_rows(path, limit=HEADER_SEARCH_ROWS):
        cells = {cell.strip() for cell in row.cells}
        for layout in load_layouts():
            if layout.headers <= cells:
                found[layout.name] = layout.source
    if not found:
        return Recognition(None, None, "no known header row in the first rows")
    if len(found) > 1:
        return Recognition(None, None, f"matches more than one layout: {', '.join(sorted(found))}")
    ((name, source),) = found.items()
    return Recognition(source, name, "")
