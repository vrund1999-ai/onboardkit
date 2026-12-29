"""Groups on a clean firm are exactly the people and households of the truth (E20-S2)."""

from collections import defaultdict
from collections.abc import Iterator
from pathlib import Path

import pytest

from onboardkit.datagen.config import resolve_config
from onboardkit.datagen.pipeline import build_rows, generate_dataset
from onboardkit.db import migrate
from onboardkit.db.engine import make_engine
from onboardkit.ingest.submit import submit
from onboardkit.matching.groups import Matches, match
from onboardkit.matching.mentions import Mention, mentions
from onboardkit.matching.names import plain
from onboardkit.matching.rules import Key, key
from onboardkit.standardize.apply import standardize

pytestmark = pytest.mark.db


@pytest.fixture
def url(test_database_url: str) -> Iterator[str]:
    migrate.upgrade(test_database_url)
    try:
        yield test_database_url
    finally:
        migrate.downgrade(test_database_url)


def test_the_groups_of_a_clean_firm_are_its_people_and_households(url: str, tmp_path: Path) -> None:
    config = resolve_config("clean", "sample", 42)
    firm = build_rows(config).firm
    dataset = generate_dataset(config, tmp_path)
    engine = make_engine(url)
    try:
        submission, _ = submit(engine, dataset.path / "exports", "First")
        standardize(engine, "First", submission.id)
        with engine.connect() as connection:
            found = mentions(connection, "First", submission.id)
            places = {
                record_id: (path, sheet or "", number)
                for record_id, path, sheet, number in connection.exec_driver_sql(
                    "select r.id, f.path, r.sheet, r.row_number from source_record r "
                    "join submission_file f on f.id = r.submission_file_id"
                )
            }
    finally:
        engine.dispose()

    text = (dataset.path / "truth" / "entity_matches.csv").read_text(encoding="utf-8")
    home_of = {
        (cells[4], cells[5], int(cells[6])): cells[1]
        for cells in (line.split(",") for line in text.splitlines())
        if cells[0] == "household"
    }
    names = {
        (p.household_id, plain(p.first_name), plain(p.last_name)): p.person_id for p in firm.people
    }

    def truth(mention: Mention) -> str:
        home = home_of[places[mention.record_id]]
        if mention.kind == "household":
            return home
        first, last = mention.facts["first_name"].value, mention.facts["last_name"].value
        return names[home, plain(first), plain(last)]

    matches: Matches = match(found)
    by_key = {key(m): m for m in found}
    for kind, groups in (("person", matches.people), ("household", matches.households)):
        expected: dict[str, set[Key]] = defaultdict(set)
        for mention in found:
            if mention.kind == kind:
                expected[truth(mention)].add(key(mention))
        mixed = [g for g in groups if len({truth(by_key[k]) for k in g}) > 1]
        assert mixed == [], kind
        assert sorted(tuple(sorted(v)) for v in expected.values()) == list(groups), kind
    assert all(candidate.evidence for candidate in matches.candidates)
