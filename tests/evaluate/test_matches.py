"""Matching candidates are stored, listed and counted against the answer key (E20-S3)."""

import shutil
from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import Engine, func, select, update
from typer.testing import CliRunner

from onboardkit.cli import app
from onboardkit.datagen.config import resolve_config
from onboardkit.datagen.pipeline import generate_dataset
from onboardkit.db import migrate
from onboardkit.db.engine import make_engine
from onboardkit.evaluate.matches import at_or_above, score_matches
from onboardkit.ingest.files import SubmissionError
from onboardkit.ingest.submit import submit
from onboardkit.matching.store import listed, run_match
from onboardkit.model import tables as t
from onboardkit.standardize.apply import standardize

pytestmark = pytest.mark.db


@pytest.fixture
def engine(test_database_url: str, monkeypatch: pytest.MonkeyPatch) -> Iterator[Engine]:
    monkeypatch.setenv("ONBOARDKIT_DATABASE_URL", test_database_url)
    migrate.upgrade(test_database_url)
    opened = make_engine(test_database_url)
    try:
        yield opened
    finally:
        opened.dispose()
        migrate.downgrade(test_database_url)


@pytest.fixture(scope="module")
def typical(tmp_path_factory: pytest.TempPathFactory) -> Path:
    config = resolve_config("typical", "sample", 42)
    return generate_dataset(config, tmp_path_factory.mktemp("typical")).path


def load(engine: Engine, dataset: Path, firm: str) -> int:
    submission, _ = submit(engine, dataset / "exports", firm)
    standardize(engine, firm, submission.id)
    return submission.id


def model(engine: Engine) -> list[list[tuple[object, ...]]]:
    tables = (t.household, t.client, t.account, t.account_owner, t.value_origin)
    with engine.connect() as connection:
        return [
            [tuple(row) for row in connection.execute(select(table).order_by(*table.c))]
            for table in tables
        ]


def count(engine: Engine, table: str) -> int:
    with engine.connect() as connection:
        query = select(func.count()).select_from(t.metadata.tables[table])
        return int(connection.execute(query).scalar_one())


def test_stored_candidates_are_complete_and_leave_the_model_alone(
    engine: Engine, typical: Path
) -> None:
    number = load(engine, typical, "First")
    before = model(engine)
    stored = run_match(engine, "First", number)
    assert model(engine) == before

    found = listed(engine, "First")
    assert found.submission_id == number
    assert len(found.pairs) == sum(stored.verdicts.values()) > 100
    for pair in found.pairs:
        assert pair.evidence
        assert all(" row " in side.where for side in (pair.left, pair.right))
    assert [p.verdict for p in found.pairs] == sorted(
        (p.verdict for p in found.pairs), key=t.VERDICTS.index
    )
    assert {p.verdict for p in listed(engine, "First", verdict="uncertain").pairs} == {"uncertain"}
    with pytest.raises(SubmissionError, match="--verdict takes one of"):
        listed(engine, "First", verdict="maybe")

    # Running again replaces them; another firm's are its own.
    counts = count(engine, "match_candidate"), count(engine, "match_evidence")
    assert run_match(engine, "First", number) == stored
    assert (count(engine, "match_candidate"), count(engine, "match_evidence")) == counts
    second = load(engine, typical, "Second")
    run_match(engine, "Second", second)
    assert listed(engine, "First").pairs == found.pairs
    assert count(engine, "match_candidate") == 2 * counts[0]
    with pytest.raises(SubmissionError, match="has no submission"):
        run_match(engine, "First", second)


def test_the_typical_sample_has_no_easy_miss_and_no_wrong_match(
    engine: Engine, typical: Path
) -> None:
    run_match(engine, "First", load(engine, typical, "First"))
    scores = score_matches(engine, "First", typical)
    for counted in scores.kinds.values():
        assert counted.wrong_pairs == () and counted.unjudged == 0
        easy = counted.levels["easy"]
        assert easy.expected > 10
        # Every easy pair is found, but where a row has no name to match on.
        assert easy.missed == easy.nameless


def test_a_threshold_would_let_through_every_grouped_match_at_or_above_it(
    engine: Engine, typical: Path
) -> None:
    run_match(engine, "First", load(engine, typical, "First"))
    made = score_matches(engine, "First", typical).kinds["person"].by_confidence
    c = t.match_candidate.c
    with engine.connect() as connection:
        grouped = list(
            connection.execute(
                select(c.confidence).where(c.kind == "person", c.verdict == "match", c.same_group)
            ).scalars()
        )
    cumulative = at_or_above(made)
    assert list(cumulative) == sorted(made, reverse=True) and len(cumulative) > 1
    for confidence, applied in cumulative.items():
        assert applied.pairs == sum(found >= Decimal(confidence) for found in grouped)
        assert applied.wrong == 0 and applied.unjudged == 0


def test_a_wrong_match_is_counted_apart_from_a_missed_one(
    engine: Engine, typical: Path, tmp_path: Path
) -> None:
    """A hand-made key: two contacts trade their person, so what matching grouped is now wrong."""
    dataset = shutil.copytree(typical, tmp_path / "altered")
    run_match(engine, "First", load(engine, dataset, "First"))
    honest = score_matches(engine, "First", dataset).kinds["person"]

    truth = dataset / "truth"
    path = truth / "provenance.csv"
    lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
    header = lines[0].rstrip("\r\n").split(",")
    rows = [line.split(",") for line in lines[1:]]
    at = {name: header.index(name) for name in ("file", "person_ids")}
    first, other = [r for r in rows if r[at["file"]] == "crm/crm_contacts.csv"][:2]
    first[at["person_ids"]], other[at["person_ids"]] = (
        other[at["person_ids"]],
        first[at["person_ids"]],
    )
    path.write_text(lines[0] + "".join(",".join(r) for r in rows), encoding="utf-8", newline="")
    # The pairs expected of those two trade with them.
    traded = {first[at["person_ids"]]: other[at["person_ids"]]}
    traded |= {new: old for old, new in traded.items()}
    path = truth / "entity_matches.csv"
    cells = [line.split(",") for line in path.read_text(encoding="utf-8").splitlines(keepends=True)]
    for row in cells[1:]:
        if row[0] == "person" and row[4] == "crm/crm_contacts.csv":
            row[1] = traded.get(row[1], row[1])
    path.write_text("".join(",".join(row) for row in cells), encoding="utf-8", newline="")

    altered = score_matches(engine, "First", dataset).kinds["person"]
    assert sum(level.wrong for level in altered.levels.values()) > 0
    assert altered.wrong_pairs
    assert sum(made.wrong for made in altered.by_confidence.values()) > 0
    assert sum(level.missed for level in altered.levels.values()) > sum(
        level.missed for level in honest.levels.values()
    )


def test_the_commands(engine: Engine, typical: Path) -> None:
    number = load(engine, typical, "First")
    runner = CliRunner()

    def run(*words: str) -> tuple[int, str]:
        result = runner.invoke(app, [*words, "--firm", "First"])
        return result.exit_code, result.output

    code, output = run("matches")
    assert code == 1 and "nothing has been matched" in output
    code, output = run("match", str(number))
    assert code == 0 and "person: " in output and "household: " in output
    code, output = run("matches", "--kind", "household", "--verdict", "match")
    assert code == 0 and "for: " in output and " row " in output
    code, output = run("score-matches", str(typical))
    assert code == 0 and "wrongly matched" in output
    assert "a merge threshold of each value would let through" in output


def test_a_submission_must_be_standardized_first(engine: Engine, typical: Path) -> None:
    number = load(engine, typical, "First")
    with engine.begin() as connection:
        connection.execute(update(t.source_record).values(standardized=None))
    with pytest.raises(SubmissionError, match="not standardized"):
        run_match(engine, "First", number)
