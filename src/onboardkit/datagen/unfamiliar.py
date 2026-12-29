"""Rename and reorder the columns of an export so the product has not seen them (E17-S1).

A layout is changed before anything is written, so the writers, the provenance key and the column
mapping key all see the same headers and positions.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import yaml

from onboardkit.datagen.rng import derive_rng
from onboardkit.datagen.sources.base import SourceProfile, TableSpec

VARIANTS_PATH = Path(__file__).with_name("unfamiliar.yaml")


@lru_cache(maxsize=1)
def load_variants() -> dict[str, dict[str, list[str]]]:
    """Level to concept to the headers that may stand for it."""
    loaded: dict[str, dict[str, list[str]]] = yaml.safe_load(
        VARIANTS_PATH.read_text(encoding="utf-8")
    )
    return loaded


def restyle(profile: SourceProfile, level: str, seed: int) -> SourceProfile:
    """``profile`` with other headers and another column order.

    A source names a concept the same way in all its tables, and the sheets of one file share
    their column order.
    """
    variants = load_variants()[level]
    return SourceProfile.model_validate(
        profile.model_dump(exclude={"tables"})
        | {"tables": [_table(profile.source, t, variants, seed) for t in profile.tables]}
    )


def _table(
    source: str, table: TableSpec, variants: dict[str, list[str]], seed: int
) -> dict[str, object]:
    columns = []
    for column in table.columns:
        rng = derive_rng(seed, "unfamiliar", source, column.concept)
        header = rng.choice(variants[column.concept])
        number = column.options.get("index", 0) + 1
        columns.append(column.model_dump() | {"header": header.replace("{n}", str(number))})
    derive_rng(seed, "unfamiliar", source, "order", table.file_name).shuffle(columns)
    return table.model_dump() | {"columns": columns}
