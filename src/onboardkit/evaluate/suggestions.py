"""How often the AI service's suggestions are right, at each confidence (E24-S2).

The counts come from recorded answers, so they are the same on every run and cost nothing to
repeat. Recording them is one billed run by a person: ``scripts/record_ai_answers.py``.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from sqlalchemy import Engine, select

from onboardkit.datagen.answer_keys.writer import read_table
from onboardkit.datagen.config import resolve_config
from onboardkit.datagen.pipeline import generate_dataset
from onboardkit.evaluate.answers import read_answer_key
from onboardkit.evaluate.matches import difficulties, truth_of
from onboardkit.ingest.submit import firm_and_submission, submit
from onboardkit.mapping.suggest import suggest_submission
from onboardkit.matching.judge import judge
from onboardkit.matching.mentions import mentions
from onboardkit.matching.rules import key
from onboardkit.matching.store import run_match
from onboardkit.model import tables as t
from onboardkit.standardize.apply import standardize

PRESET, SIZE, SEED = "typical", "sample", 42
LEVELS_OF_HEADERS = ("believable", "unclear")
JUDGED_PAIRS = 40  # the surest uncertain pairs; each is one request

Counts = dict[str, Any]


class NotAskedError(Exception):
    """The service gave no answer, so there is nothing to score."""


def _tally(into: Counts, path: tuple[str, ...], outcome: str) -> None:
    for name in path:
        into = into.setdefault(name, {})
    into[outcome] = into.get(outcome, 0) + 1


def _sorted(counts: Counts) -> Counts:
    return {
        name: _sorted(value) if isinstance(value, dict) else value
        for name, value in sorted(counts.items())
    }


def _meanings(dataset: Path) -> list[dict[str, str]]:
    rows = read_table(dataset / "truth" / "column_mappings.csv")
    return [r for r in rows if r["sheet"] not in ("Summary", "Archive")]


def right_columns(known: Path, unfamiliar: Path) -> dict[tuple[str, str], str | None]:
    """(file, header) of the unfamiliar dataset to the usual header of the same meaning."""

    def meaning(row: dict[str, str]) -> tuple[str, str, str, str]:
        return row["file"], row["sheet"], row["concept"], row["slice"]

    usual = {meaning(row): row["header"] for row in _meanings(known)}
    return {(row["file"], row["header"]): usual.get(meaning(row)) for row in _meanings(unfamiliar)}


def score_mappings(
    engine: Engine,
    firm: str,
    submission_id: int,
    right: dict[tuple[str, str], str | None],
    into: Counts,
) -> None:
    """Count each suggested column right or wrong, by its confidence."""
    m, files = t.column_mapping.c, t.submission_file.c
    with engine.connect() as connection:
        firm_id = firm_and_submission(connection, firm, submission_id)
        suggested = connection.execute(
            select(files.path, m.columns)
            .join(t.submission_file, files.id == m.submission_file_id)
            .where(
                m.firm_id == firm_id,
                files.submission_id == submission_id,
                m.origin == "service",
                m.status != "superseded",
            )
        ).all()
    for path, columns in suggested:
        for entry in columns:
            outcome = "right" if entry["to"] == right[path, entry["header"]] else "wrong"
            _tally(into, (f"{entry['confidence']:.2f}",), outcome)


def score_judgments(engine: Engine, firm: str, submission_id: int, dataset: Path) -> Counts:
    """Count the suggestions on uncertain pairs, by difficulty and confidence."""
    answers = read_answer_key(dataset)
    c, s, r = t.match_candidate.c, t.match_suggestion.c, t.source_record.c
    with engine.connect() as connection:
        firm_id = firm_and_submission(connection, firm, submission_id)
        found = mentions(connection, firm, submission_id)
        at = {
            record: (file, sheet or "", number)
            for record, file, sheet, number in connection.execute(
                select(r.id, r.file, r.sheet, r.row_number).where(r.firm_id == firm_id)
            )
        }
        judged = connection.execute(
            select(
                c.kind,
                c.left_record_id,
                c.left_slot,
                c.right_record_id,
                c.right_slot,
                s.answer,
                s.confidence,
            )
            .join(t.match_suggestion, s.candidate_id == c.id)
            .where(c.firm_id == firm_id, c.submission_id == submission_id)
        ).all()
    truth = truth_of(dataset, answers, found, at)
    difficulty = difficulties(dataset)
    rows_of = {(m.kind, key(m)): at[m.record_id] for m in found}
    levels = ("easy", "moderate", "hard")
    counts: Counts = {}
    for kind, left, left_slot, right, right_slot, answer, confidence in judged:
        sides = [(kind, (left, left_slot)), (kind, (right, right_slot))]
        people = [truth.get(side) for side in sides]
        if None in people:
            _tally(counts, ("not judged",), "pairs")
            continue
        hardest = max(
            (
                difficulty.get((kind, person, rows_of[side]), "easy")
                for side, person in zip(sides, people, strict=True)
                if person is not None
            ),
            key=levels.index,
        )
        if answer == "unsure":
            outcome = "unsure"
        else:
            outcome = "right" if (answer == "same") == (people[0] == people[1]) else "wrong"
        _tally(counts, (hardest, f"{confidence:.2f}"), outcome)
    return counts


def _sources(exports: Path) -> dict[str, str]:
    """Whose export each file is: the name of its folder."""
    return {
        p.relative_to(exports).as_posix(): p.parent.name for p in exports.rglob("*") if p.is_file()
    }


def measure_suggestions(engine: Engine, root: Path, client: Any = None) -> Counts:
    """Ask, or replay, what the scored datasets need answered, and score the answers.

    Uses the service as ``ONBOARDKIT_AI`` says. Mappings confirmed earlier are not reused, so
    that it is the service that is scored.
    """
    known = generate_dataset(resolve_config(PRESET, SIZE, SEED), root / "known").path
    columns: Counts = {}
    for level in LEVELS_OF_HEADERS:
        config = resolve_config(PRESET, SIZE, SEED, overrides={"unfamiliar": {"level": level}})
        dataset = generate_dataset(config, root / level).path
        firm = f"suggestions-{level}"
        exports = dataset / "exports"
        number = submit(engine, exports, firm, _sources(exports))[0].id
        for asked in suggest_submission(engine, firm, number, client, remember=False):
            if not asked.proposed:
                raise NotAskedError(f"{level} {asked.path}: {asked.note}")
        counted = columns.setdefault(level, {})
        score_mappings(engine, firm, number, right_columns(known, dataset), counted)

    firm = "suggestions-pairs"
    number = submit(engine, known / "exports", firm)[0].id
    standardize(engine, firm, number)
    run_match(engine, firm, number)
    judged = judge(engine, firm, number, limit=JUDGED_PAIRS, client=client)
    if judged.why_not:
        raise NotAskedError(f"pairs: {judged.why_not}")
    return _sorted({"columns": columns, "pairs": score_judgments(engine, firm, number, known)})
