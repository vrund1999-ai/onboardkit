"""Unfamiliar exports: headers and column order the product has not seen (E17-S1)."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import pytest

from onboardkit.datagen.answer_keys.column_mappings import verify_column_mappings
from onboardkit.datagen.answer_keys.provenance import verify_provenance
from onboardkit.datagen.config import (
    DatasetConfig,
    UnfamiliarConfig,
    canonical_json,
    dataset_id,
    resolve_config,
)
from onboardkit.datagen.pipeline import generate_dataset, make_exporters
from onboardkit.datagen.standard import file_checksums
from onboardkit.datagen.truth.builder import build_firm
from onboardkit.datagen.truth.profile import load_profile
from onboardkit.datagen.unfamiliar import load_variants
from onboardkit.ingest.recognize import load_layouts, recognize

LEVELS = ("believable", "unclear")


def config(level: str | None, seed: int = 42) -> DatasetConfig:
    overrides = {"unfamiliar": {"level": level}} if level else None
    return resolve_config("typical", "sample", seed, overrides)


def usual_headers() -> tuple[set[str], set[str]]:
    """Every header the sources normally write, and every concept they write."""
    made = config(None)
    firm = build_firm(load_profile(), 3, made.seed, made.as_of_date)
    columns = [
        column
        for exporter in make_exporters(firm, made).values()
        for table in exporter.profile.tables
        for column in table.columns
    ]
    return {c.header for c in columns}, {c.concept for c in columns}


@pytest.mark.parametrize("level", LEVELS)
def test_every_concept_has_headers_of_its_own(level: str) -> None:
    usual, concepts = usual_headers()
    variants = load_variants()[level]
    assert set(variants) == concepts
    every = [header for headers in variants.values() for header in headers]
    assert [h for h, count in Counter(every).items() if count > 1] == []
    known = usual.union(*(layout.headers for layout in load_layouts()))
    numbered = {h.replace("{n}", n) for h in every for n in ("1", "2")}
    assert numbered & known == set()


@pytest.mark.parametrize("level", LEVELS)
@pytest.mark.parametrize("seed", [1, 42, 99])
def test_nothing_is_recognized_and_the_keys_still_match(
    tmp_path: Path, level: str, seed: int
) -> None:
    result = generate_dataset(config(level, seed), tmp_path)
    exports = sorted(p for p in (result.path / "exports").rglob("*") if p.is_file())
    assert len(exports) == 5
    assert [recognize(path).layout for path in exports] == [None] * 5
    assert verify_column_mappings(result.path) == []
    assert verify_provenance(result.path) == []


def test_the_order_of_columns_changes() -> None:
    plain = make_exporters(build_firm(load_profile(), 3, 42, config(None).as_of_date), config(None))
    changed = make_exporters(
        build_firm(load_profile(), 3, 42, config(None).as_of_date), config("believable")
    )
    before = [c.concept for c in plain["crm"].profile.table("contacts").columns]
    after = [c.concept for c in changed["crm"].profile.table("contacts").columns]
    assert sorted(before) == sorted(after) and before != after


def test_the_same_seed_and_level_give_the_same_files(tmp_path: Path) -> None:
    first = generate_dataset(config("unclear"), tmp_path / "a")
    second = generate_dataset(config("unclear"), tmp_path / "b")
    assert file_checksums(first.path) == file_checksums(second.path)


def test_a_dataset_without_the_setting_does_not_mention_it(tmp_path: Path) -> None:
    plain = config(None)
    assert "unfamiliar" not in canonical_json(plain)
    result = generate_dataset(plain, tmp_path)
    manifest = json.loads((result.path / "manifest.json").read_text(encoding="utf-8"))
    assert "unfamiliar" not in manifest["config"]
    changed = plain.model_copy(update={"unfamiliar": UnfamiliarConfig(level="unclear")})
    assert dataset_id(changed) != dataset_id(plain)


def test_an_unknown_level_is_refused() -> None:
    with pytest.raises(ValueError, match="believable"):
        config("strange")
