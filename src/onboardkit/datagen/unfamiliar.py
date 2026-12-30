"""Rename and reorder the columns of an export so the product has not seen them (E17-S1), and
add columns that mean nothing to the model (E17-S2).

A layout is changed before anything is written, so the writers, the provenance key and the column
mapping key all see the same headers and positions.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import yaml

from onboardkit.datagen.rng import derive_rng
from onboardkit.datagen.sources.base import FillerKind, SourceProfile, TableSpec

VARIANTS_PATH = Path(__file__).with_name("unfamiliar.yaml")

# Headers of the columns that belong nowhere. Some are close to a real concept without being one.
FILLERS: dict[str, dict[FillerKind, tuple[str, ...]]] = {
    "believable": {
        "code": ("Review Code", "Branch Code", "Internal Code"),
        "flag": ("eDelivery", "VIP Flag", "Mail Opt Out"),
        "initials": ("Entered By", "Keyed By", "Checked By"),
        "sequence": ("Seq No", "Line Item", "Batch Seq"),
        "date": ("Ref Date", "Load Date", "Extract Date"),
    },
    "unclear": {
        "code": ("XC1", "KD", "ZCd"),
        "flag": ("Ind", "YN", "Chk"),
        "initials": ("Init", "By", "Op"),
        "sequence": ("Seq", "Ln#", "Ct"),
        "date": ("Dt9", "LD", "RfD"),
    },
}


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
        | {"tables": [_table(profile.source, t, variants, level, seed) for t in profile.tables]}
    )


def _table(
    source: str, table: TableSpec, variants: dict[str, list[str]], level: str, seed: int
) -> dict[str, object]:
    columns = []
    for column in table.columns:
        rng = derive_rng(seed, "unfamiliar", source, column.concept)
        header = rng.choice(variants[column.concept])
        number = column.options.get("index", 0) + 1
        columns.append(column.model_dump() | {"header": header.replace("{n}", str(number))})
    derive_rng(seed, "unfamiliar", source, "order", table.file_name).shuffle(columns)
    fillers = _fillers(source, table.file_name, len(columns), level, seed)
    return table.model_dump() | {"columns": columns, "fillers": fillers}


def _fillers(
    source: str, file_name: str, real: int, level: str, seed: int
) -> list[dict[str, object]]:
    """One to three filler columns. Sheets of one file get the same ones in the same places."""
    rng = derive_rng(seed, "unfamiliar", source, "fillers", file_name)
    kinds = rng.sample(sorted(FILLERS[level]), rng.randint(1, 3))
    positions = sorted(rng.sample(range(real + len(kinds)), len(kinds)))
    return [
        {
            "header": rng.choice(FILLERS[level][kind]),
            "kind": kind,
            "position": position,
            "seed": seed,
            "stream": f"{source}/{file_name}",
        }
        for kind, position in zip(kinds, positions, strict=True)
    ]
