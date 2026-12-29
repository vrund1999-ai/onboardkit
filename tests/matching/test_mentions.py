"""Mentions of a generated firm, checked against its answer key (E20-S1)."""

import csv
import json
from collections.abc import Iterator
from pathlib import Path

import pytest

from onboardkit.datagen.config import resolve_config
from onboardkit.datagen.pipeline import generate_dataset
from onboardkit.db import migrate
from onboardkit.db.engine import make_engine
from onboardkit.ingest.submit import submit
from onboardkit.matching.mentions import Mention, mentions
from onboardkit.standardize.apply import standardize

pytestmark = pytest.mark.db


@pytest.fixture
def url(test_database_url: str) -> Iterator[str]:
    migrate.upgrade(test_database_url)
    try:
        yield test_database_url
    finally:
        migrate.downgrade(test_database_url)


@pytest.mark.parametrize("preset", ["clean", "typical", "nightmare"])
def test_every_person_row_of_the_key_is_mentioned_and_cited(
    url: str, tmp_path: Path, preset: str
) -> None:
    dataset = generate_dataset(resolve_config(preset, "sample", 42), tmp_path)
    engine = make_engine(url)
    try:
        submission, _ = submit(engine, dataset.path / "exports", "First")
        standardize(engine, "First", submission.id)
        with engine.connect() as connection:
            found = mentions(connection, "First", submission.id)
            raw = {
                record_id: (sheet, number)
                for record_id, sheet, number in connection.exec_driver_sql(
                    "select id, sheet, row_number from source_record"
                )
            }
            places = {
                record_id: (path, sheet or "", number)
                for record_id, path, sheet, number in connection.exec_driver_sql(
                    "select r.id, f.path, r.sheet, r.row_number from source_record r "
                    "join submission_file f on f.id = r.submission_file_id"
                )
            }
            data = {
                places[record_id]
                for (record_id,) in connection.exec_driver_sql(
                    "select id from source_record where role = 'data'"
                )
            }
    finally:
        engine.dispose()

    with (dataset.path / "truth" / "entity_matches.csv").open(encoding="utf-8") as handle:
        expected = {
            (row["file"], row["sheet"], int(row["row_number"]))
            for row in csv.DictReader(handle)
            if row["entity_type"] == "person"
        }
    # The archive sheet of closed accounts is not data (E11), so it mentions nobody.
    assert {sheet for _, sheet, _ in expected - data} <= {"Archive"}
    spoken = {places[r] for m in found for r in (m.record_id, *m.linked)}
    assert expected & data and sorted((expected & data) - spoken) == []

    for mention in found:
        assert mention.facts or "no_name" in mention.flags, mention
        for fact in (*mention.facts.values(), *mention.accounts):
            assert fact.value and fact.column and fact.record_id in raw, mention
    assert len({(m.record_id, m.slot) for m in found}) == len(found)
    _check_kinds(found)


def _check_kinds(found: list[Mention]) -> None:
    by_source = {(m.source, m.kind) for m in found}
    assert by_source == {
        ("crm", "person"),
        ("crm", "household"),
        ("custodian", "person"),
        ("book_of_business", "person"),
        ("book_of_business", "household"),
    }
    assert any(m.accounts and m.linked for m in found if m.source == "crm")
    two_owners = [m for m in found if m.slot == "owner 2"]
    assert two_owners and all(m.facts["tax_id_last4"].shared for m in two_owners)


def test_a_row_that_names_nobody_is_kept_and_marked(url: str, tmp_path: Path) -> None:
    dataset = generate_dataset(resolve_config("clean", "sample", 42), tmp_path)
    accounts = dataset.path / "exports" / "custodian" / "custodian_accounts.csv"
    lines = accounts.read_text(encoding="utf-8-sig").splitlines()
    cells = next(csv.reader([lines[3]]))
    cells[7:9] = ["Trust", ""]  # one word cannot be read as a person's name
    lines[3] = ",".join(json.dumps(cell) for cell in cells)
    accounts.write_text("\n".join(lines) + "\n", encoding="utf-8-sig")
    engine = make_engine(url)
    try:
        submission, _ = submit(engine, dataset.path / "exports", "First")
        standardize(engine, "First", submission.id)
        with engine.connect() as connection:
            found = mentions(connection, "First", submission.id)
    finally:
        engine.dispose()
    [kept] = [m for m in found if m.source == "custodian" and "unreadable_name" in m.flags]
    assert kept.facts["name_text"].value == "Trust" and kept.row_number == 4
