"""Say what became of one row of a submitted file (E13-S3).

The model is the one built last, so a row of an earlier submission keeps its cells and clean
values but has no facts. Every read is limited to one firm.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from sqlalchemy import Connection, Engine, func, select

from onboardkit.ingest.files import SubmissionError
from onboardkit.ingest.submit import find_firm, firm_and_submission
from onboardkit.lineage.values import client_name
from onboardkit.model import tables as t

NOTHING_NEW = "no fact was taken from this row: it states nothing another row had not supplied"
NOT_STANDARDIZED = "submission {} has not been standardized"
REBUILT = "the model has since been rebuilt from another submission, so no facts are listed"


@dataclass(frozen=True)
class Cell:
    column: str  # empty when the row has no header above it
    text: str  # as written
    filled_from: int | None  # the row whose value this empty cell takes


@dataclass(frozen=True)
class Clean:
    column: str
    value: Any
    flags: tuple[str, ...]


@dataclass(frozen=True)
class Became:
    entity: str  # "account MC100001", "holding VTI in account MC100001"
    facts: tuple[str, ...]  # taken from this row
    not_used: tuple[str, ...]  # stated here, but taken from another source


@dataclass(frozen=True)
class RowTrace:
    file: str
    sheet: str | None
    row_number: int
    submission_id: int
    role: str | None  # None when the file has no recognized layout
    role_reason: str | None
    cells: tuple[Cell, ...]
    values: tuple[Clean, ...]
    became: tuple[Became, ...]
    reason: str | None  # why it was not fully used, or gave no fact
    repeats: str | None = None  # the row this one repeats, such as "crm/crm_contacts.csv row 2"


def trace_row(
    engine: Engine,
    firm: str,
    file: str,
    row_number: int,
    sheet: str | None = None,
    submission_id: int | None = None,
) -> RowTrace:
    """What became of row ``row_number`` of ``file``, by default in its latest submission."""
    path = file.replace("\\", "/")
    with engine.connect() as connection:
        firm_id = find_firm(connection, firm)
        if submission_id is not None:
            firm_and_submission(connection, firm, submission_id)
        file_id, submission = _file(connection, firm_id, path, submission_id)
        r = t.source_record.c
        in_file = (r.firm_id == firm_id, r.submission_file_id == file_id)
        sheets = [s for (s,) in connection.execute(select(r.sheet).where(*in_file).distinct()) if s]
        if sheet is None and len(sheets) > 1:
            raise SubmissionError(f"{path} has several sheets; give --sheet: {_listed(sheets)}")
        if sheet is not None and sheet not in sheets:
            raise SubmissionError(f"{path} has no sheet {sheet!r}: {_listed(sheets)}")
        if sheet is None and sheets:
            sheet = sheets[0]
        in_sheet = (*in_file, r.sheet.is_(None) if sheet is None else r.sheet == sheet)
        record = connection.execute(
            select(t.source_record).where(*in_sheet, r.row_number == row_number)
        ).one_or_none()
        if record is None:
            where = f"sheet {sheet!r} of {path}" if sheet else path
            raise SubmissionError(f"{where} has no row {row_number}")
        became = _became(connection, firm_id, record.id)
        header = _header(connection, in_sheet, record)
        return RowTrace(
            path,
            sheet,
            row_number,
            submission,
            record.role,
            record.role_reason,
            _cells(header, record),
            tuple(
                Clean(column, result["value"], tuple(result["flags"]))
                for column, result in _in_column_order(header, record)
            ),
            became,
            _reason(connection, firm_id, submission, record, became),
            _repeats(connection, firm_id, record.repeat_of_id),
        )


def _repeats(connection: Connection, firm_id: int, record_id: int | None) -> str | None:
    if record_id is None:
        return None
    r = t.source_record.c
    query = select(r.file, r.sheet, r.row_number).where(r.firm_id == firm_id, r.id == record_id)
    return place(*connection.execute(query).one())


def place(file: str, sheet: str | None, row_number: int) -> str:
    """Where a row is, for a person."""
    return f"{file}{f' [{sheet}]' if sheet else ''} row {row_number}"


def _listed(sheets: list[str]) -> str:
    return ", ".join(sorted(sheets)) or "it has none"


def _file(
    connection: Connection, firm_id: int, path: str, submission_id: int | None
) -> tuple[int, int]:
    f = t.submission_file.c
    query = select(f.id, f.submission_id, f.outcome, f.detail).where(
        f.firm_id == firm_id, f.path == path
    )
    if submission_id is not None:
        query = query.where(f.submission_id == submission_id)
    found = connection.execute(query.order_by(f.submission_id.desc()).limit(1)).one_or_none()
    if found is None:
        where = f"submission {submission_id}" if submission_id else "any submission"
        raise SubmissionError(f"there is no file {path!r} in {where}")
    if found.outcome != "loaded":
        why = found.detail or found.outcome
        raise SubmissionError(f"{path} was not loaded, so it has no rows: {why}")
    return found.id, found.submission_id


def _header(connection: Connection, in_sheet: tuple[Any, ...], record: Any) -> list[str]:
    """The column names of the nearest header row above, or of the row itself if it is one."""
    r = t.source_record.c
    text = connection.execute(
        select(r.raw_text)
        .where(*in_sheet, r.role == "header", r.id <= record.id)
        .order_by(r.id.desc())
        .limit(1)
    ).scalar()
    return [cell.strip() for cell in json.loads(text)] if text else []


def _cells(header: list[str], record: Any) -> tuple[Cell, ...]:
    written = json.loads(record.raw_text or "[]")
    names = list(header) if record.role == "data" else []
    written += [""] * (len(names) - len(written))
    names += [""] * (len(written) - len(names))
    filled = record.filled or {}
    return tuple(
        Cell(name, text, int(filled[name]["from_row"]) if name in filled else None)
        for name, text in zip(names, written, strict=True)
    )


def _in_column_order(header: list[str], record: Any) -> list[tuple[str, Any]]:
    """The standardized results as the columns stand; JSON storage does not keep their order."""
    results = record.standardized or {}
    return [(name, results[name]) for name in dict.fromkeys(header) if name in results]


def _became(connection: Connection, firm_id: int, record_id: int) -> tuple[Became, ...]:
    """The entities with a fact stated on this row, fetched with their names in one query."""
    o = t.value_origin.c
    account = t.account.alias("own_account")
    holder = t.account.alias("holder")  # the account of a balance or holding
    security = t.security.alias("own_security")
    held = t.security.alias("held")
    balance, holding, client, household = t.balance, t.holding, t.client, t.household
    query = (
        select(
            o.fact,
            o.chosen,
            o.household_id,
            o.client_id,
            o.account_id,
            o.balance_id,
            o.security_id,
            o.holding_id,
            account.c.account_number.label("number"),
            holder.c.account_number.label("holder"),
            security.c.identifier.label("symbol"),
            held.c.identifier.label("held"),
            client.c.first_name,
            client.c.last_name,
            client.c.suffix,
            household.c.name,
        )
        .select_from(
            t.value_origin.outerjoin(account, account.c.id == o.account_id)
            .outerjoin(balance, balance.c.id == o.balance_id)
            .outerjoin(holding, holding.c.id == o.holding_id)
            .outerjoin(
                holder, holder.c.id == func.coalesce(balance.c.account_id, holding.c.account_id)
            )
            .outerjoin(security, security.c.id == o.security_id)
            .outerjoin(held, held.c.id == holding.c.security_id)
            .outerjoin(client, client.c.id == o.client_id)
            .outerjoin(household, household.c.id == o.household_id)
        )
        .where(o.firm_id == firm_id, o.source_record_id == record_id)
        .order_by(o.id)
    )

    def label(row: Any) -> str:
        if row.account_id is not None:
            return f"account {row.number}"
        if row.balance_id is not None:
            return f"balance of account {row.holder}"
        if row.holding_id is not None:
            return f"holding {row.held} in account {row.holder}"
        if row.client_id is not None:
            return f"client {client_name(row)}".rstrip()
        if row.household_id is not None:
            return f"household {row.name or ''}".rstrip()
        return f"security {row.symbol}"

    found: dict[str, tuple[dict[str, None], dict[str, None]]] = {}  # ordered sets
    for row in connection.execute(query):
        facts, not_used = found.setdefault(label(row), ({}, {}))
        (facts if row.chosen else not_used)[row.fact] = None
    return tuple(
        Became(name, tuple(facts), tuple(not_used)) for name, (facts, not_used) in found.items()
    )


def _reason(
    connection: Connection,
    firm_id: int,
    submission_id: int,
    record: Any,
    became: tuple[Became, ...],
) -> str | None:
    if record.role != "data":
        return None  # the role and its reason say why
    if record.standardized is None:
        return NOT_STANDARDIZED.format(submission_id)
    reason = why_not_used(record.unused_reason, any(b.facts for b in became))
    if reason == NOTHING_NEW and not _in_model(connection, firm_id, submission_id):
        return REBUILT
    return reason


def why_not_used(unused_reason: str | None, gave_a_fact: bool) -> str | None:
    """Why a standardized data row was not used; ``None`` when it was."""
    if unused_reason:
        return unused_reason
    return None if gave_a_fact else NOTHING_NEW


def rows_with_facts(connection: Connection, firm_id: int, submission_id: int) -> set[int]:
    """The source records of the submission that some fact of the model was taken from."""
    o, r, f = t.value_origin.c, t.source_record.c, t.submission_file.c
    found = connection.execute(
        select(o.source_record_id)
        .select_from(
            t.value_origin.join(t.source_record, r.id == o.source_record_id).join(
                t.submission_file, f.id == r.submission_file_id
            )
        )
        .where(o.firm_id == firm_id, f.submission_id == submission_id, o.chosen)
        .distinct()
    )
    return set(found.scalars())


def _in_model(connection: Connection, firm_id: int, submission_id: int) -> bool:
    s = t.submission.c
    query = select(s.in_model).where(s.firm_id == firm_id, s.id == submission_id)
    return bool(connection.execute(query).scalar_one())
