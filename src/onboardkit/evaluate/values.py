"""Every standardized value marked against the answer key (E16-S2).

The pipeline can only be as right as its source, so a value that differs from the truth is its
mistake only when nothing explains the difference.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sqlalchemy import Engine, select

from onboardkit.evaluate.answers import Row, read_answer_key
from onboardkit.evaluate.check import require_exports_of
from onboardkit.evaluate.expected import (
    CUSTODIAN,
    NOT_FACTS,
    SOURCE_IDS,
    Expected,
    matches,
    reads_as_said,
)
from onboardkit.ingest.mapped import approved_names
from onboardkit.ingest.records import data_rows
from onboardkit.lineage.rows import place
from onboardkit.model import tables as t
from onboardkit.report.rows import model_firm

CORRECT = "correct"
FLAGGED = "flagged"
SOURCE_DIFFERS = "source differs"
WRONG = "wrong"
OUTCOMES = (CORRECT, FLAGGED, SOURCE_DIFFERS, WRONG)


@dataclass(frozen=True)
class Wrong:
    file: str
    sheet: str | None
    row_number: int
    column: str
    original: str
    read: Any
    expected: tuple[Any, ...]

    @property
    def where(self) -> str:
        return f"{place(self.file, self.sheet, self.row_number)}, {self.column}"


@dataclass(frozen=True)
class Column:
    source: str
    file: str
    column: str
    outcomes: Counter[str]


@dataclass(frozen=True)
class Values:
    columns: tuple[Column, ...]  # by source, file and column
    without_truth: int  # cells about something the truth does not hold, not scored
    wrong: tuple[Wrong, ...]

    @property
    def totals(self) -> Counter[str]:
        return sum((c.outcomes for c in self.columns), Counter())


def outcome(
    expected: Expected,
    concept: str,
    owner: int,
    row: Row,
    written: Row,
    original: str,
    result: dict[str, Any],
) -> str | None:
    """The outcome of one cell; ``None`` when there is nothing to hold it against.

    ``written`` is the row the text is on, which differs from ``row`` for a filled-down value.
    """
    truth = expected.truth(concept, owner, row)
    read = result["value"]
    fold = row.source == CUSTODIAN or concept in SOURCE_IDS
    if any(matches(read, value, fold) for value in truth):
        return CORRECT
    said = expected.source_says(concept, written, original)
    if not truth and not said and row.stale:
        return None  # a listing the firm no longer holds: there is no true account
    if result["flags"]:
        return FLAGGED
    if any(reads_as_said(read, text, concept) for text in said):
        return SOURCE_DIFFERS
    return WRONG


def score_values(engine: Engine, firm: str, submission_id: int, dataset: Path) -> Values:
    """Score every standardized cell of a submission that holds a fact."""
    key = read_answer_key(dataset)
    expected = Expected(dataset)
    columns: dict[tuple[str, str, str], Counter[str]] = {}
    wrong: list[Wrong] = []
    without_truth = 0
    f, r = t.submission_file.c, t.source_record.c
    with engine.connect() as connection:
        firm_id, _ = model_firm(connection, firm, submission_id)
        require_exports_of(connection, firm_id, submission_id, key, dataset)
        files = connection.execute(
            select(f.id, f.path)
            .where(f.firm_id == firm_id, f.submission_id == submission_id)
            .order_by(f.path)
        ).all()
        for file_id, path in files:
            query = select(r.id, r.standardized).where(
                r.firm_id == firm_id, r.submission_file_id == file_id
            )
            results = dict(connection.execute(query).all())
            # The key knows a mapped column by the header the file gives it.
            mapped = approved_names(connection, firm_id, file_id) or {}
            written_as = {to: header for header, to in mapped.items()}
            for data in data_rows(connection, firm_id, file_id):
                row = key.rows.get((path, data.sheet or "", data.row_number))
                if row is None:  # reported by the row check
                    continue
                for column, original in data.values.items():
                    concept, owner = expected.columns.get(
                        (path, data.sheet or "", written_as.get(column, column)), ("", 0)
                    )
                    if not concept or concept in NOT_FACTS or not original.strip():
                        continue
                    result = (results[data.record_id] or {}).get(column) or {
                        "value": None,
                        "flags": [],
                    }
                    number = data.filled.get(column, data.row_number)
                    written = key.rows.get((path, data.sheet or "", number), row)
                    found = outcome(expected, concept, owner, row, written, original, result)
                    if found is None:
                        without_truth += 1
                        continue
                    columns.setdefault((row.source, path, column), Counter())[found] += 1
                    if found == WRONG:
                        wrong.append(
                            Wrong(
                                path,
                                data.sheet,
                                data.row_number,
                                column,
                                original,
                                result["value"],
                                tuple(expected.truth(concept, owner, row)),
                            )
                        )
    return Values(
        tuple(Column(*named, counted) for named, counted in sorted(columns.items())),
        without_truth,
        tuple(wrong),
    )
