"""The scores of fixed datasets, as they are recorded and compared (E16-S3).

A score is exact counts only, so it is the same on every machine and every run. An improvement
differs from the record as much as a regression does: the record always says what the code does.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from sqlalchemy import Engine

from onboardkit.datagen.config import resolve_config
from onboardkit.datagen.pipeline import generate_dataset
from onboardkit.evaluate.check import check_rows_and_lineage
from onboardkit.evaluate.matches import LEVELS, Made, at_or_above, score_matches
from onboardkit.evaluate.values import OUTCOMES, score_values
from onboardkit.ingest.submit import submit
from onboardkit.matching.store import run_match
from onboardkit.standardize.apply import standardize

# Name to preset, size and seed: every mess level at sample size, and the demo dataset.
SCORED_DATASETS: dict[str, tuple[str, str, int]] = {
    "clean": ("clean", "sample", 42),
    "typical": ("typical", "sample", 42),
    "nightmare": ("nightmare", "sample", 42),
    "demo": ("typical", "default", 42),
}
NOT_SCORED = "not scored"
GUIDANCE = (
    "Scores changed. If the change is intended, run scripts/update_expected_scores.py and commit "
    "what it rewrites."
)

Score = dict[str, Any]


def measure(engine: Engine, name: str, root: Path) -> Score:
    """Generate one of the scored datasets under ``root``, load it as firm ``name`` and score it."""
    dataset = generate_dataset(resolve_config(*SCORED_DATASETS[name]), root).path
    submission, _ = submit(engine, dataset / "exports", name)
    standardize(engine, name, submission.id)
    found = check_rows_and_lineage(engine, name, submission.id, dataset)
    values = score_values(engine, name, submission.id, dataset)
    totals = values.totals
    run_match(engine, name, submission.id)
    matched = score_matches(engine, name, dataset, submission.id).kinds
    return {
        "matches": {
            kind: {
                level: {
                    "expected": counted.levels[level].expected,
                    "found": counted.levels[level].found,
                    "wrong": counted.levels[level].wrong,
                }
                for level in LEVELS
            }
            for kind, counted in matched.items()
        },
        "merges by confidence": {
            confidence: {"pairs": made.pairs, "wrong": made.wrong, "unjudged": made.unjudged}
            for confidence, made in matched["person"].by_confidence.items()
        },
        "rows": {
            "expected": found.rows_expected,
            "lost": len(found.lost),
            "unknown": len(found.unknown),
        },
        "lineage": {
            "citations": found.citations,
            "misplaced": len(found.misplaced),
            "facts": found.facts,
            "uncited": len(found.uncited),
        },
        "values": {outcome: totals[outcome] for outcome in OUTCOMES}
        | {NOT_SCORED: values.without_truth},
        "columns": {
            f"{column.file}, {column.column}": {
                outcome: column.outcomes[outcome] for outcome in OUTCOMES
            }
            for column in values.columns
        },
    }


def differences(recorded: Score, actual: Score, under: str = "") -> list[str]:
    """Each count that is not as recorded, naming where it sits; empty when they match."""
    found = []
    for name in sorted(recorded.keys() | actual.keys()):
        where = f"{under}{name}"
        before, now = recorded.get(name), actual.get(name)
        if isinstance(before, dict) or isinstance(now, dict):
            found += differences(before or {}, now or {}, f"{where} > ")
        elif before != now:
            found.append(f"{where}: recorded {before}, now {now}")
    return found


def page(scores: dict[str, Score], version: str) -> str:
    """The recorded totals in plain words, as ``docs/scores.md``."""

    def row(cells: list[str]) -> str:
        return f"| {' | '.join(cells)} |"

    def table(first: list[str], cells: dict[str, list[int]]) -> list[str]:
        lines = [row(first), row(["---"] + ["---:"] * (len(first) - 1))]
        return lines + [row([name, *(f"{n:,}" for n in found)]) for name, found in cells.items()]

    named = {name: scores[name] for name in SCORED_DATASETS}
    loaded = {
        name: [
            score["rows"]["expected"],
            score["rows"]["lost"],
            score["lineage"]["misplaced"],
            score["lineage"]["uncited"],
        ]
        for name, score in named.items()
    }
    read = {
        name: [sum(score["values"][o] for o in OUTCOMES)] + [score["values"][o] for o in OUTCOMES]
        for name, score in named.items()
    }
    matched = {
        (name, kind): [
            sum(score["matches"][kind][level][count] for level in LEVELS)
            for count in ("expected", "found", "wrong")
        ]
        for name, score in named.items()
        for kind in ("person", "household")
    }
    pairs = [
        row(
            [
                name,
                kind,
                f"{expected:,}",
                f"{found:,}",
                f"{expected - found:,}",
                f"{wrong:,}",
            ]
        )
        for (name, kind), (expected, found, wrong) in matched.items()
    ]
    thresholds = [
        row([name, confidence, f"{made.pairs:,}", f"{made.wrong:,}", f"{made.unjudged:,}"])
        for name, score in named.items()
        for confidence, made in at_or_above(
            {c: Made(**counts) for c, counts in score["merges by confidence"].items()}
        ).items()
    ]
    lines = [
        "# Scores against the answer key",
        "",
        "How well onboardkit reads the synthetic datasets, whose right answers are known. "
        f"Generator version {version}, seed 42.",
        "",
        "`scripts/update_expected_scores.py` writes this page. Do not edit it by hand: a test "
        "compares it with the recorded scores, and another compares those with what the code does.",
        "",
        "`clean`, `typical` and `nightmare` are the sample-size datasets of those mess levels; "
        "`demo` is the `typical` dataset at default size.",
        "",
        "## Is everything there, and traceable?",
        "",
        *table(
            ["Dataset", "Rows", "Rows lost", "Facts cited to the wrong row", "Facts citing no row"],
            loaded,
        ),
        "",
        "## Were the values read correctly?",
        "",
        *table(
            ["Dataset", "Values", "Correct", "Flagged", "Source differs", "Wrong"],
            read,
        ),
        "",
        "- **Correct:** says what is true.",
        "- **Flagged:** differs, and onboardkit said a person should look.",
        "- **Source differs:** read faithfully from a source that says something else, such as a "
        "typo or a stale balance.",
        "- **Wrong:** onboardkit's own mistake.",
        "",
        "## Did matching find the right pairs?",
        "",
        "Pairs of rows about one person or household, matched by rules alone.",
        "",
        row(["Dataset", "Kind", "Expected", "Found", "Missed", "Wrong"]),
        row(["---", "---"] + ["---:"] * 4),
        *pairs,
        "",
        "## What would a merge threshold let through?",
        "",
        "The person matches at or above each value, which a firm's merge threshold would no longer "
        "ask about. Not every one changes the model: an adult named on a household line, say, "
        "has nothing there to merge.",
        "",
        row(["Dataset", "Threshold", "Matches", "Wrong", "Cannot be judged"]),
        row(["---"] + ["---:"] * 4),
        *thresholds,
        "",
        "`onboardkit score` shows the same for one submission, column by column; see "
        "[getting started](getting-started.md).",
    ]
    return "\n".join(lines) + "\n"
