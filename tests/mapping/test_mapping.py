"""An unfamiliar file is mapped by a person, approved, and only then read (E19-S1)."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
import yaml
from sqlalchemy import Engine, func, select

from onboardkit.datagen.answer_keys.writer import read_table
from onboardkit.datagen.config import resolve_config
from onboardkit.datagen.pipeline import DatasetResult, generate_dataset
from onboardkit.db import migrate
from onboardkit.db.engine import make_engine
from onboardkit.evaluate.values import score_values
from onboardkit.ingest.files import SubmissionError
from onboardkit.ingest.submit import submit
from onboardkit.mapping import store
from onboardkit.mapping.document import read, write
from onboardkit.model import tables as t
from onboardkit.standardize.apply import standardize

pytestmark = pytest.mark.db

SOURCES = {"custodian": "custodian", "crm": "crm", "book_of_business": "book_of_business"}


def _layout(path: str) -> str:
    name = Path(path).stem
    return {
        "custodian_accounts": "custodian_accounts",
        "custodian_positions": "custodian_positions",
        "crm_contacts": "crm_contacts",
        "crm_linked_accounts": "crm_linked_accounts",
    }.get(name, "book_of_business")


def mappings_from_keys(known: Path, unfamiliar: Path) -> dict[str, tuple[str, list[store.Entry]]]:
    """What a person would answer: each new header to the usual header of the same meaning."""

    def meanings(dataset: Path) -> list[dict[str, str]]:
        return read_table(dataset / "truth" / "column_mappings.csv")

    usual = {
        (row["file"], row["sheet"], row["concept"], row["slice"]): row["header"]
        for row in meanings(known)
    }
    found: dict[str, dict[str, str | None]] = {}
    for row in meanings(unfamiliar):
        if row["sheet"] in ("Summary", "Archive"):
            continue
        key = (row["file"], row["sheet"], row["concept"], row["slice"])
        found.setdefault(row["file"], {})[row["header"]] = usual.get(key)
    return {
        path: (_layout(path), [store.Entry(h, to) for h, to in columns.items()])
        for path, columns in found.items()
    }


@pytest.fixture(scope="module")
def datasets(tmp_path_factory: pytest.TempPathFactory) -> tuple[DatasetResult, DatasetResult]:
    def made(name: str, **options: Any) -> DatasetResult:
        config = resolve_config("typical", "sample", 42, **options)
        return generate_dataset(config, tmp_path_factory.mktemp(name))

    level = {"unfamiliar": {"level": "believable"}}
    return made("known"), made("unfamiliar", overrides=level)


@pytest.fixture
def engine(test_database_url: str) -> Iterator[Engine]:
    migrate.upgrade(test_database_url)
    opened = make_engine(test_database_url)
    try:
        yield opened
    finally:
        opened.dispose()
        migrate.downgrade(test_database_url)


def submitted(engine: Engine, dataset: DatasetResult, firm: str) -> int:
    exports = dataset.path / "exports"
    sources = {
        p.relative_to(exports).as_posix(): SOURCES[p.parent.name]
        for p in exports.rglob("*")
        if p.is_file()
    }
    return submit(engine, exports, firm, sources)[0].id


def count(engine: Engine, table: Any) -> int:
    with engine.connect() as connection:
        return int(connection.execute(select(func.count()).select_from(table)).scalar_one())


def test_an_approved_mapping_reads_like_the_known_layout(
    engine: Engine, datasets: tuple[DatasetResult, DatasetResult], tmp_path: Path
) -> None:
    known, unfamiliar = datasets
    usual = submit(engine, known.path / "exports", "Usual")[0].id
    standardize(engine, "Usual", usual)
    expected = score_values(engine, "Usual", usual, known.path)

    number = submitted(engine, unfamiliar, "New")
    answers = mappings_from_keys(known.path, unfamiliar.path)
    assert [f.state for f in store.overview(engine, "New", number)] == ["unmapped"] * 5
    for path, (layout, entries) in answers.items():
        store.propose(engine, "New", number, path, layout, entries)

    # Proposed is not applied.
    outcome = standardize(engine, "New", number)
    assert all(report.skipped for report in outcome.files)

    for path in answers:
        assert store.approve(engine, "New", number, path)["data"] > 0
    outcome = standardize(engine, "New", number)
    assert [report.skipped for report in outcome.files] == [None] * 5
    scored = score_values(engine, "New", number, unfamiliar.path)
    assert scored.wrong == expected.wrong == ()
    assert scored.without_truth == expected.without_truth
    assert scored.totals == expected.totals
    assert scored.totals["correct"] > 1000

    # The file the template writes reads back as the mapping that stands.
    path, (layout, entries) = next(iter(answers.items()))
    template = tmp_path / "mapping.yaml"
    template.write_text(write(engine, "New", number, path), encoding="utf-8")
    again = read(template)
    assert again[:2] == (path, layout)
    assert {e.header: e.to for e in again[2]} == {e.header: e.to for e in entries}


def test_what_cannot_be_applied_is_refused(
    engine: Engine, datasets: tuple[DatasetResult, DatasetResult], tmp_path: Path
) -> None:
    known, unfamiliar = datasets
    number = submitted(engine, unfamiliar, "New")
    answers = mappings_from_keys(known.path, unfamiliar.path)
    path = "custodian/custodian_accounts.csv"
    layout, entries = answers[path]

    def refused(match: str, to_layout: str, changed: list[store.Entry]) -> None:
        with pytest.raises(SubmissionError, match=match):
            store.propose(engine, "New", number, path, to_layout, changed)

    refused("a custodian file is one of", "crm_contacts", entries)
    refused("say what every column is", layout, entries[1:])
    refused("the file has no column", layout, [*entries, store.Entry("Nonsense", None)])
    mapped = [e for e in entries if e.to]
    other = [e for e in entries if e is not mapped[0]]
    refused("has no column 'Nope'", layout, [*other, store.Entry(mapped[0].header, "Nope")])
    refused("two columns", layout, [*other, store.Entry(mapped[0].header, mapped[1].to)])

    nothing = [store.Entry(e.header, None) for e in entries]
    store.propose(engine, "New", number, path, layout, nothing)
    with pytest.raises(SubmissionError, match="needs a column for"):
        store.approve(engine, "New", number, path)
    store.reject(engine, "New", number, path)
    with pytest.raises(SubmissionError, match="no mapping"):
        store.approve(engine, "New", number, path)
    assert count(engine, t.column_mapping) == 1

    # Without a stated source the rows are not kept, so there is nothing to map.
    unstated = submit(engine, unfamiliar.path / "exports", "Other")[0].id
    with pytest.raises(SubmissionError, match="--source"):
        write(engine, "Other", unstated, path)
    assert {f.state for f in store.overview(engine, "Other", unstated)} == {"not stored"}

    broken = tmp_path / "broken.yaml"
    broken.write_text(yaml.safe_dump({"file": path}), encoding="utf-8")
    with pytest.raises(SubmissionError, match="not a mapping file"):
        read(broken)
