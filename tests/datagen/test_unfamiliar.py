"""Unfamiliar exports: headers and column order the product has not seen (E17-S1)."""

from __future__ import annotations

import csv
import json
from collections import Counter
from pathlib import Path

import pytest
from openpyxl import load_workbook

from onboardkit.datagen.answer_keys.column_mappings import verify_column_mappings
from onboardkit.datagen.answer_keys.provenance import verify_provenance
from onboardkit.datagen.answer_keys.writer import read_table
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
from onboardkit.datagen.unfamiliar import FILLERS, load_variants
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


@pytest.mark.parametrize("level", LEVELS)
def test_no_filler_header_is_one_that_means_something(level: str) -> None:
    usual, _ = usual_headers()
    renamed = [h for headers in load_variants()[level].values() for h in headers]
    known = usual.union(*(layout.headers for layout in load_layouts()))
    known |= {h.replace("{n}", n) for h in renamed for n in ("1", "2")}
    fillers = [h for headers in FILLERS[level].values() for h in headers]
    assert len(set(fillers)) == len(fillers)
    assert set(fillers) & known == set()


def cells(dataset: Path, file: str, sheet: str) -> list[list[object]]:
    path = dataset / "exports" / file
    if sheet:
        workbook = load_workbook(path, read_only=True, data_only=True)
        try:
            return [list(row) for row in workbook[sheet].iter_rows(values_only=True)]
        finally:
            workbook.close()
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return [list(row) for row in csv.reader(handle)]


@pytest.mark.parametrize("level", LEVELS)
def test_without_the_fillers_the_files_are_as_they_were(
    tmp_path: Path, level: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    filled = generate_dataset(config(level), tmp_path / "filled").path
    monkeypatch.setattr("onboardkit.datagen.unfamiliar._fillers", lambda *_: [])
    bare = generate_dataset(config(level), tmp_path / "bare").path

    keys = read_table(filled / "truth" / "column_mappings.csv")
    sheets: dict[tuple[str, str], list[dict[str, str]]] = {}
    for entry in keys:
        sheets.setdefault((entry["file"], entry["sheet"]), []).append(entry)
    per_file: dict[str, int] = {}
    for (file, sheet), entries in sheets.items():
        entries.sort(key=lambda e: int(e["column_position"]))
        fillers = {i for i, e in enumerate(entries) if "filler column" in e["notes"]}
        if sheet == "Summary":
            assert fillers == set()
            continue
        assert 1 <= len(fillers) <= 3
        assert {entries[i]["concept"] for i in fillers} == {"none"}
        assert per_file.setdefault(file, len(fillers)) == len(fillers)
        header_row = next(row for row in cells(filled, file, sheet) if entries[0]["header"] in row)
        assert header_row[: len(entries)] == [e["header"] for e in entries]

        def real(row: list[object], fillers: set[int] = fillers) -> list[object]:
            return [value for i, value in enumerate(row) if i not in fillers or len(row) == 1]

        def trimmed(rows: list[list[object]]) -> list[list[object]]:
            # A workbook pads every row to its width; a title or trailer line has one cell.
            out = []
            for row in rows:
                while row and row[-1] in (None, ""):
                    row = row[:-1]
                out.append(row)
            return out

        kept = trimmed([real(row) for row in cells(filled, file, sheet)])
        assert kept == trimmed(cells(bare, file, sheet)), (file, sheet)


def test_output_without_the_setting_has_no_fillers(tmp_path: Path) -> None:
    result = generate_dataset(config(None), tmp_path)
    entries = read_table(result.path / "truth" / "column_mappings.csv")
    assert not [e for e in entries if "filler column" in e["notes"]]


def test_an_unknown_level_is_refused() -> None:
    with pytest.raises(ValueError, match="believable"):
        config("strange")
