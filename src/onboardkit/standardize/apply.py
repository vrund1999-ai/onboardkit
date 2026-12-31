"""Standardize every data row of one submission and record what changed (E12-S4).

The original text stays in ``source_record.raw_text``; the clean values go in
``source_record.standardized``. Running again computes the same result.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from functools import lru_cache
from pathlib import Path
from typing import Any, NamedTuple

import yaml
from sqlalchemy import Connection, Engine, bindparam, delete, insert, select, update

from onboardkit.ingest.files import SubmissionError
from onboardkit.ingest.records import DataRow, data_rows
from onboardkit.ingest.submit import find_firm, firm_and_submission
from onboardkit.matching.mentions import mentions, reference
from onboardkit.model import log
from onboardkit.model import tables as t
from onboardkit.model.thresholds import of_firm
from onboardkit.reconcile.health import measure
from onboardkit.standardize.amounts import parse_money, parse_quantity
from onboardkit.standardize.build import (
    Decisions,
    Model,
    SubmittedFileRows,
    build_model,
)
from onboardkit.standardize.categories import category
from onboardkit.standardize.contact import address_line, phone, postal_code, state
from onboardkit.standardize.dates import parse_date
from onboardkit.standardize.identifiers import (
    AccountShape,
    account_number,
    account_shape,
    source_key,
)
from onboardkit.standardize.names import clean_name, full_name, name_suffix
from onboardkit.standardize.result import Result

_COLUMNS = Path(__file__).with_name("columns.yaml")
_REPORT_DATE = re.compile(r"(?:Report date|Updated):\s*(.+)")


class Context(NamedTuple):
    reference: date
    shape: AccountShape | None


def _text(text: str, _: Context) -> Result[str]:
    value = text.strip()
    return Result(value or None)


CONVERTERS: dict[str, Callable[[str, Context], Result[Any]]] = {
    "text": _text,
    "date": lambda text, c: parse_date(text, c.reference),
    "money": lambda text, _: parse_money(text),
    "quantity": lambda text, _: parse_quantity(text),
    "account_number": lambda text, c: account_number(text, c.shape),
    "key": lambda text, _: source_key(text),
    "name": lambda text, _: clean_name(text),
    "suffix": lambda text, _: name_suffix(text),
    "owner": lambda text, _: full_name(text),
    "phone": lambda text, _: phone(text),
    "state": lambda text, _: state(text),
    "postal_code": lambda text, _: postal_code(text),
    "address": lambda text, _: address_line(text),
    **{
        kind: (lambda text, _, kind=kind: category(kind, text))
        for kind in ("account_type", "account_status", "household_role", "asset_class")
    },
}


@lru_cache(maxsize=1)
def column_map() -> dict[str, dict[str, str]]:
    """Layout name to column header to converter name."""
    loaded: dict[str, dict[str, str]] = yaml.safe_load(_COLUMNS.read_text(encoding="utf-8"))
    return loaded


def _stored(value: Any) -> Any:
    """The value as JSON."""
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, Decimal):
        return f"{value:f}"
    if isinstance(value, tuple):  # a name or an address
        return value._asdict()  # type: ignore[attr-defined]
    return value


def _changed(value: Any, original: str) -> bool:
    """Whether the clean value says something in a different way from the original."""
    if value is None:
        return False
    if isinstance(value, Decimal):
        try:
            return Decimal(original) != value
        except InvalidOperation:
            return True
    if isinstance(value, date):
        return value.isoformat() != original
    if isinstance(value, tuple):
        return ", ".join(str(part) for part in value if part) != original
    return bool(value != original)


def convert(converter: str, original: str, context: Context) -> dict[str, Any]:
    result = CONVERTERS[converter](original, context)
    return {
        "value": _stored(result.value),
        "changed": _changed(result.value, original),
        "flags": list(result.flags),
    }


@dataclass(frozen=True)
class Flagged:
    sheet: str | None
    row_number: int
    column: str
    original: str
    flags: tuple[str, ...]


@dataclass(frozen=True)
class FileReport:
    path: str
    skipped: str | None  # why nothing was standardized
    rows: int = 0
    values: int = 0  # values with text
    changed: int = 0
    flagged: tuple[Flagged, ...] = ()


@dataclass(frozen=True)
class Outcome:
    files: list[FileReport]
    model: Model


def _report_date(
    connection: Connection, firm_id: int, file_id: int
) -> tuple[date, int, str] | None:
    """The file's report date, the source record stating it, and the text it was written as."""
    records = t.source_record.c
    preamble = connection.execute(
        select(records.id, records.raw_text)
        .where(
            records.firm_id == firm_id,
            records.submission_file_id == file_id,
            records.role == "preamble",
        )
        .order_by(records.id)
    )
    for record_id, text in preamble:
        for cell in json.loads(text):
            if found := _REPORT_DATE.fullmatch(str(cell).strip()):
                written = re.sub(r"^(\d{1,2})-([A-Za-z]{3})-(\d{4})$", r"\1 \2 \3", found[1])
                if value := parse_date(written, date.max).value:
                    return value, record_id, found[1]
    return None


def _standardize_file(
    connection: Connection,
    rows: list[DataRow],
    columns: dict[str, str],
    context: Context,
    path: str,
) -> FileReport:
    values = changed = 0
    flagged = []
    updates = []
    for row in rows:
        results = {}
        for column, converter in columns.items():
            if column not in row.values:
                continue
            original = row.values[column]
            result = convert(converter, original, context)
            results[column] = result
            values += bool(original.strip())
            changed += result["changed"]
            if result["flags"]:
                flags = tuple(result["flags"])
                flagged.append(Flagged(row.sheet, row.row_number, column, original, flags))
        updates.append({"record": row.record_id, "results": results})
    if updates:
        connection.execute(
            update(t.source_record)
            .where(t.source_record.c.id == bindparam("record"))
            .values(standardized=bindparam("results")),
            updates,
        )
    return FileReport(path, None, len(rows), values, changed, tuple(flagged))


def standardize(
    engine: Engine, firm: str, submission_id: int, as_of: date | None = None
) -> Outcome:
    """Standardize one submission and build the model from it, in one transaction.

    A file's own report date settles its two-digit years; a file without one uses ``as_of``,
    or else the latest report date in the submission.
    """
    with engine.begin() as connection:
        firm_id = firm_and_submission(connection, firm, submission_id)
        # One rebuild of a firm at a time (E14-S1): without this, two runs each delete the old
        # model and insert their own. "No key update" does not hold up rows that refer to the firm.
        connection.execute(
            select(t.firm.c.id).where(t.firm.c.id == firm_id).with_for_update(key_share=True)
        )
        files = t.submission_file.c
        found = connection.execute(
            select(files.id, files.path, files.layout, files.outcome, files.source_system_id)
            .where(files.firm_id == firm_id, files.submission_id == submission_id)
            .order_by(files.path)
        ).all()
        dates = {f.id: _report_date(connection, firm_id, f.id) for f in found}
        fallback = as_of or max((d[0] for d in dates.values() if d), default=None)
        columns = column_map()
        rows = {
            f.id: data_rows(connection, firm_id, f.id)
            for f in found
            if f.outcome == "loaded" and f.layout in columns
        }
        shape = account_shape(
            row.values.get("Acct #", "")
            for f in found
            if f.id in rows and str(f.layout).startswith("custodian")
            for row in rows[f.id]
        )
        reports = []
        for f in found:
            if f.id not in rows:
                reason = "no recognized layout" if f.outcome == "loaded" else f.outcome
                reports.append(FileReport(f.path, reason))
                continue
            stated = dates[f.id]
            reference = stated[0] if stated else fallback
            if reference is None:
                raise SubmissionError(
                    "no file of this submission has a report date; give --as-of YYYY-MM-DD"
                )
            context = Context(reference, shape)
            report = _standardize_file(connection, rows[f.id], columns[f.layout], context, f.path)
            reports.append(report)
        model = _build(connection, firm_id, submission_id, [f for f in found if f.id in rows])
        return Outcome(reports, model)


def decisions_for(connection: Connection, firm_id: int, submission_id: int) -> Decisions:
    d = t.match_decision.c
    query = (
        select(t.match_decision)
        .where(d.firm_id == firm_id, d.submission_id == submission_id)
        .order_by(d.decided_at, d.id)
    )
    said: dict[str, list[tuple[tuple[int, str], tuple[int, str]]]] = {}
    for row in connection.execute(query):
        pair = ((row.left_record_id, row.left_slot), (row.right_record_id, row.right_slot))
        said.setdefault(row.decision, []).append(pair)
    decided = {frozenset(pair) for pairs in said.values() for pair in pairs}
    confident = _confident(connection, firm_id, submission_id)
    automatic = [pair for pair in confident if frozenset(pair) not in decided]
    return Decisions(said.get("approved", []), said.get("rejected", []), automatic)


def _confident(
    connection: Connection, firm_id: int, submission_id: int
) -> dict[tuple[tuple[int, str], tuple[int, str]], Decimal]:
    """The person matches a threshold lets through, surest first, with their confidence.

    A match the rules kept out of a group, because another record conflicts, is not one.
    """
    threshold = of_firm(connection, firm_id).merge
    if threshold is None:
        return {}
    c = t.match_candidate.c
    query = (
        select(t.match_candidate)
        .where(
            c.firm_id == firm_id,
            c.submission_id == submission_id,
            c.kind == "person",
            c.verdict == "match",
            c.same_group,
            c.confidence >= threshold,
        )
        .order_by(
            c.confidence.desc(), c.left_record_id, c.left_slot, c.right_record_id, c.right_slot
        )
    )
    return {
        ((r.left_record_id, r.left_slot), (r.right_record_id, r.right_slot)): r.confidence
        for r in connection.execute(query)
    }


def _record_automatic(
    connection: Connection, firm_id: int, submission_id: int, model: Model
) -> None:
    """Keep which pairs a threshold applied, in place of what an earlier build kept.

    What it applies for the first time, and what it no longer applies, goes on the record.
    """
    m = t.threshold_merge.c
    before = {
        (
            row.submission_id,
            (row.left_record_id, row.left_slot),
            (row.right_record_id, row.right_slot),
        ): row.confidence
        for row in connection.execute(select(t.threshold_merge).where(m.firm_id == firm_id))
    }
    confidence = (
        _confident(connection, firm_id, submission_id) if model.applied.by_threshold else {}
    )
    after = {
        (submission_id, left, right): confidence[left, right]
        for left, right in model.applied.by_threshold
    }
    _log_changes(connection, firm_id, before, after)
    connection.execute(delete(t.threshold_merge).where(m.firm_id == firm_id))
    if not after:
        return
    connection.execute(
        insert(t.threshold_merge),
        [
            {
                "firm_id": firm_id,
                "submission_id": submission,
                "left_record_id": left[0],
                "left_slot": left[1],
                "right_record_id": right[0],
                "right_slot": right[1],
                "confidence": sure,
            }
            for (submission, left, right), sure in after.items()
        ],
    )


_Applied = dict[tuple[int, tuple[int, str], tuple[int, str]], Decimal]


def _log_changes(connection: Connection, firm_id: int, before: _Applied, after: _Applied) -> None:
    """Record the pairs that differ, named as a person would name them (E25-S2).

    Names, not record ids, so that the same files submitted again change nothing.
    """
    if not before and not after:
        return
    firm = connection.execute(select(t.firm.c.name).where(t.firm.c.id == firm_id)).scalar_one()
    numbers = {submission for submission, _, _ in [*before, *after]}
    names = {
        (number, (found.record_id, found.slot)): reference(found)
        for number in numbers
        for found in mentions(connection, firm, number)
    }

    def named(applied: _Applied) -> dict[str, tuple[int, Decimal]]:
        found = {}
        for (number, left, right), sure in applied.items():
            sides = sorted(names.get((number, s), f"record {s[0]}:{s[1]}") for s in (left, right))
            found[f"person {' = '.join(sides)}"] = (number, sure)
        return found

    was, now = named(before), named(after)
    changes = (
        ("match applied by threshold", now, now.keys() - was.keys()),
        ("match no longer applied by threshold", was, was.keys() - now.keys()),
    )
    for action, applied, subjects in changes:
        for sure in sorted({applied[s][1] for s in subjects}, reverse=True):
            log.record(
                connection,
                firm_id,
                action,
                [(s, applied[s][0], None) for s in sorted(subjects) if applied[s][1] == sure],
                log.THRESHOLD,
                f"confidence {sure:.2f}",
            )


def _build(connection: Connection, firm_id: int, submission_id: int, files: list[Any]) -> Model:
    """Build the model from the submission's standardized files and its decisions."""
    built = [
        SubmittedFileRows(
            f.id, f.path, f.layout, f.source_system_id, _report_date(connection, firm_id, f.id)
        )
        for f in files
    ]
    model = build_model(
        connection, firm_id, built, decisions_for(connection, firm_id, submission_id)
    )
    _record_automatic(connection, firm_id, submission_id, model)
    connection.execute(
        update(t.submission)
        .where(t.submission.c.firm_id == firm_id)
        .values(in_model=t.submission.c.id == submission_id)
    )
    measure(connection, firm_id, submission_id)
    return model


def build_if_held(connection: Connection, firm_id: int, submission_id: int) -> bool:
    """Build the model again if it holds this submission, in the caller's transaction."""
    s, files = t.submission.c, t.submission_file.c
    held = connection.execute(
        select(s.in_model).where(s.firm_id == firm_id, s.id == submission_id)
    ).scalar_one()
    if not held:
        return False
    found = connection.execute(
        select(files.id, files.path, files.layout, files.source_system_id)
        .where(
            files.firm_id == firm_id,
            files.submission_id == submission_id,
            files.outcome == "loaded",
            files.layout.in_(column_map()),
        )
        .order_by(files.path)
    ).all()
    _build(connection, firm_id, submission_id, list(found))
    return True


def rebuild(engine: Engine, firm: str, submission_id: int | None = None) -> tuple[int, Model]:
    """Build the model again from stored values, so that decisions take effect (E22-S2).

    ``submission_id`` defaults to the submission the model holds.
    """
    with engine.begin() as connection:
        firm_id = find_firm(connection, firm)
        # As in ``standardize``: one rebuild of a firm at a time.
        connection.execute(
            select(t.firm.c.id).where(t.firm.c.id == firm_id).with_for_update(key_share=True)
        )
        if submission_id is None:
            held = select(t.submission.c.id).where(
                t.submission.c.firm_id == firm_id, t.submission.c.in_model
            )
            submission_id = connection.execute(held).scalar()
            if submission_id is None:
                raise SubmissionError(
                    f"firm {firm!r} has no model yet; run `onboardkit standardize` first"
                )
        firm_and_submission(connection, firm, submission_id)
        files = t.submission_file.c
        columns = column_map()
        query = (
            select(files.id, files.path, files.layout, files.source_system_id)
            .where(
                files.firm_id == firm_id,
                files.submission_id == submission_id,
                files.outcome == "loaded",
                files.layout.in_(columns),
            )
            .order_by(files.path)
        )
        found = list(connection.execute(query))
        r = t.source_record.c
        done = select(r.id).where(
            r.firm_id == firm_id,
            r.submission_file_id.in_([f.id for f in found]),
            r.standardized.is_not(None),
        )
        if not connection.execute(done.limit(1)).first():
            raise SubmissionError(
                f"submission {submission_id} is not standardized; run "
                "`onboardkit standardize` first"
            )
        return submission_id, _build(connection, firm_id, submission_id, found)
