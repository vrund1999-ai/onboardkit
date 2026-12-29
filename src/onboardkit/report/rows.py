"""Account for every row of every file of one submission (E15-S1).

Returns plain objects; how they are shown is the caller's business. Every read is limited to
one firm.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass

from sqlalchemy import Connection, Engine, select

from onboardkit.ingest.files import SubmissionError
from onboardkit.ingest.submit import firm_and_submission
from onboardkit.lineage.rows import rows_with_facts, why_not_used
from onboardkit.model import tables as t

USED = "used"
NOT_DATA = "not data"
NOT_USED = "not fully used"
NOTHING_NEW = "added nothing new"
# The order categories are counted in.
CATEGORIES = (USED, NOT_USED, NOTHING_NEW, NOT_DATA)
NOT_CLASSIFIED = "the file has no recognized layout"
NOT_STANDARDIZED = "submission {0} has not been standardized; run `standardize {0}` first"
REPLACED = (
    "the model has since been rebuilt from another submission; "
    "run `standardize {0}` again to report on this one"
)


@dataclass(frozen=True)
class Row:
    sheet: str | None
    row_number: int
    category: str  # one of CATEGORIES
    reason: str | None  # for a row that is not data or not fully used


@dataclass(frozen=True)
class Count:
    category: str
    reason: str | None
    rows: tuple[Row, ...]


@dataclass(frozen=True)
class FileAccount:
    path: str
    source: str | None
    outcome: str  # "loaded", "unrecognized" or "unreadable"
    detail: str | None  # why it was not loaded
    rows: tuple[Row, ...]  # every row read, in file order


@dataclass(frozen=True)
class RowReport:
    submission_id: int
    firm: str
    files: tuple[FileAccount, ...]


def counts(rows: Iterable[Row]) -> tuple[Count, ...]:
    """The rows of each category and reason; together they are all the rows."""
    found: dict[tuple[str, str | None], list[Row]] = {}
    for row in rows:
        found.setdefault((row.category, row.reason), []).append(row)
    order = sorted(found, key=lambda key: (CATEGORIES.index(key[0]), key[1] or ""))
    return tuple(
        Count(category, reason, tuple(found[category, reason])) for category, reason in order
    )


def row_ranges(rows: Iterable[Row]) -> str:
    """Row numbers as ranges, such as "rows 2-9, 12", sheet by sheet."""
    sheets: dict[str | None, list[list[int]]] = {}
    for row in rows:
        ranges = sheets.setdefault(row.sheet, [])
        if ranges and row.row_number == ranges[-1][1] + 1:
            ranges[-1][1] = row.row_number
        else:
            ranges.append([row.row_number, row.row_number])
    parts = []
    for sheet, ranges in sheets.items():
        listed = ", ".join(str(a) if a == b else f"{a}-{b}" for a, b in ranges)
        noun = "row" if len(ranges) == 1 and ranges[0][0] == ranges[0][1] else "rows"
        parts.append(f"[{sheet}] {noun} {listed}" if sheet else f"{noun} {listed}")
    return "; ".join(parts)


def by_source(files: Iterable[FileAccount]) -> tuple[tuple[str | None, int, Counter[str]], ...]:
    """For each source: its number of files and its rows by category."""
    found: dict[str | None, list[FileAccount]] = {}
    for file in files:
        found.setdefault(file.source, []).append(file)
    return tuple(
        (source, len(theirs), Counter(row.category for f in theirs for row in f.rows))
        for source, theirs in sorted(found.items(), key=lambda item: item[0] or "")
    )


def report_rows(engine: Engine, firm: str, submission_id: int) -> RowReport:
    """Every row of the submission the firm's model was built from, and what came of it."""
    with engine.connect() as connection:
        firm_id, name = model_firm(connection, firm, submission_id)
        with_facts = rows_with_facts(connection, firm_id, submission_id)
        f, r, s = t.submission_file.c, t.source_record.c, t.source_system.c
        files = connection.execute(
            select(f.id, f.path, f.outcome, f.detail, s.kind)
            .select_from(t.submission_file.outerjoin(t.source_system, s.id == f.source_system_id))
            .where(f.firm_id == firm_id, f.submission_id == submission_id)
            .order_by(f.path)
        ).all()
        accounts = []
        for file in files:
            records = connection.execute(
                select(r.id, r.sheet, r.row_number, r.role, r.role_reason, r.unused_reason)
                .where(r.firm_id == firm_id, r.submission_file_id == file.id)
                .order_by(r.id)
            )
            rows = []
            for record in records:
                reason: str | None
                if record.role is None:
                    category, reason = NOT_DATA, NOT_CLASSIFIED
                elif record.role != "data":
                    category, reason = NOT_DATA, f"{record.role}: {record.role_reason}"
                else:
                    reason = why_not_used(record.unused_reason, record.id in with_facts)
                    if reason is None:
                        category = USED
                    elif record.unused_reason:
                        category = NOT_USED
                    else:
                        category, reason = NOTHING_NEW, None
                rows.append(Row(record.sheet, record.row_number, category, reason))
            accounts.append(
                FileAccount(file.path, file.kind, file.outcome, file.detail, tuple(rows))
            )
    return RowReport(submission_id, name, tuple(accounts))


def model_firm(connection: Connection, firm: str, submission_id: int) -> tuple[int, str]:
    """The firm's id and name, after checking the model was built from the submission."""
    firm_id = firm_and_submission(connection, firm, submission_id)
    name = connection.execute(select(t.firm.c.name).where(t.firm.c.id == firm_id)).scalar_one()
    _require_model_of(connection, firm_id, submission_id)
    return firm_id, name


def _require_model_of(connection: Connection, firm_id: int, submission_id: int) -> None:
    s, r, f = t.submission.c, t.source_record.c, t.submission_file.c
    in_model = connection.execute(
        select(s.in_model).where(s.firm_id == firm_id, s.id == submission_id)
    ).scalar_one()
    if in_model:
        return
    standardized = connection.execute(
        select(r.id)
        .join_from(t.source_record, t.submission_file, f.id == r.submission_file_id)
        .where(r.firm_id == firm_id, f.submission_id == submission_id, r.standardized.is_not(None))
        .limit(1)
    ).scalar()
    message = NOT_STANDARDIZED if standardized is None else REPLACED
    raise SubmissionError(message.format(submission_id))
