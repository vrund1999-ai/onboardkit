"""Propose what the columns of a file mean, approve or reject it, and apply what is approved.

Nothing changes until a person approves (E19-S1). A mapping names a known layout and, for every
column of the file, the column of that layout it stands for, or null for one not carried over.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from sqlalchemy import Connection, Engine, bindparam, func, insert, select, update

from onboardkit.ingest.classify import classify
from onboardkit.ingest.files import SubmissionError
from onboardkit.ingest.fill import fill_down
from onboardkit.ingest.mapped import translated
from onboardkit.ingest.read import Row
from onboardkit.ingest.recognize import Layout, layout_named
from onboardkit.ingest.submit import firm_and_submission
from onboardkit.mapping import table
from onboardkit.matching.store import forget_records
from onboardkit.model import log
from onboardkit.model import tables as t
from onboardkit.standardize.apply import build_if_held, column_map


@dataclass(frozen=True)
class Entry:
    header: str
    to: str | None
    confidence: float | None = None  # of a suggestion; a person's choice has none
    reason: str | None = None


@dataclass(frozen=True)
class Mapped:
    """A file that needs or has a mapping."""

    path: str
    source: str | None
    state: str  # "unmapped", "proposed", "approved", "rejected", "withdrawn" or "not stored"
    layout: str | None = None


def check_entries(source: str, layout: str, headers: Sequence[str], entries: list[Entry]) -> None:
    """Refuse a mapping that could not be applied, or that leaves a column unsaid."""
    known = table.source_layouts(source)
    if layout not in known:
        raise SubmissionError(f"a {source} file is one of: {', '.join(known)}; not {layout!r}")
    listed = [e.header for e in entries]
    if unknown := sorted(set(listed) - set(headers)):
        raise SubmissionError(f"the file has no column {', '.join(map(repr, unknown))}")
    if unsaid := [h for h in headers if h not in listed]:
        raise SubmissionError(
            f"say what every column is (null to leave it out): {', '.join(map(repr, unsaid))}"
        )
    targets = [e.to for e in entries if e.to is not None]
    allowed = column_map()[layout]
    if wrong := sorted({to for to in targets if to not in allowed}):
        raise SubmissionError(
            f"{layout} has no column {', '.join(map(repr, wrong))}; it has: {', '.join(allowed)}"
        )
    if twice := sorted({to for to in targets if targets.count(to) > 1}):
        raise SubmissionError(f"two columns are mapped to {', '.join(map(repr, twice))}")


def _required(layout: Layout, targets: set[str]) -> None:
    if missing := sorted(layout.headers - targets):
        raise SubmissionError(
            f"a {layout.name} file needs a column for {', '.join(map(repr, missing))}"
        )


def propose(
    engine: Engine,
    firm: str,
    submission_id: int,
    path: str,
    layout: str,
    entries: list[Entry],
    origin: str = "hand",
    who: str | None = None,
    why: str | None = None,
) -> None:
    """Store a mapping to be approved. It changes nothing else."""
    with engine.begin() as connection:
        found = table.stored_file(connection, firm, submission_id, path)
        headers = [c.header for c in table.columns(found, table.stored_rows(connection, found))]
        check_entries(found.source, layout, headers, entries)
        c = t.column_mapping.c
        connection.execute(
            update(t.column_mapping)
            .where(
                c.firm_id == found.firm_id,
                c.submission_file_id == found.file_id,
                c.status == "proposed",
            )
            .values(status="superseded", decided_at=func.now())
        )
        connection.execute(
            insert(t.column_mapping).values(
                firm_id=found.firm_id,
                submission_file_id=found.file_id,
                layout=layout,
                columns=[e.__dict__ for e in entries],
                origin=origin,
                status="proposed",
            )
        )
        if origin == "hand":  # what the service or memory offers is not anyone's decision
            _log(connection, found, submission_id, "mapping proposed", layout, who, why)


def _log(
    connection: Connection,
    found: table.StoredFile,
    submission_id: int,
    action: str,
    layout: str,
    who: str | None,
    why: str | None,
) -> None:
    subject = f"mapping of {found.path} as {layout}"
    log.record(connection, found.firm_id, action, [(subject, submission_id, None)], who, why)


def latest(connection: Connection, found: table.StoredFile) -> Any:
    """The newest mapping of a file that still stands, or None."""
    c = t.column_mapping.c
    return connection.execute(
        select(c.id, c.layout, c.columns, c.origin, c.status, c.approved_by)
        .where(
            c.firm_id == found.firm_id,
            c.submission_file_id == found.file_id,
            c.status != "superseded",
        )
        .order_by(c.id.desc())
        .limit(1)
    ).one_or_none()


def remembered(
    connection: Connection, found: table.StoredFile, headers: Sequence[str]
) -> tuple[str, list[Entry]] | None:
    """The newest mapping a person approved, for any firm, of a file with these headers (E23-S1).

    The one read across firms. It takes the layout and what each header stands for, nothing else.
    A mapping already rejected for this file is passed over.
    """
    c = t.column_mapping.c
    layouts = table.source_layouts(found.source)
    turned_down = [
        (row.layout, _meanings(row.columns))
        for row in connection.execute(
            select(c.layout, c.columns).where(
                c.firm_id == found.firm_id,
                c.submission_file_id == found.file_id,
                ((c.origin == "remembered") & (c.status == "rejected")) | (c.status == "withdrawn"),
            )
        )
    ]
    confirmed = connection.execute(
        select(c.layout, c.columns)
        .where(c.status == "approved", c.approved_by == "person", c.layout.in_(layouts))
        .order_by(c.decided_at.desc(), c.id.desc())
    )
    for row in confirmed:
        meanings = _meanings(row.columns)
        if set(meanings) != set(headers) or (row.layout, meanings) in turned_down:
            continue
        return row.layout, [Entry(h, meanings[h], 1.0, "confirmed before") for h in headers]
    return None


def _meanings(columns: list[dict[str, Any]]) -> dict[str, str | None]:
    return {e["header"]: e["to"] for e in columns}


def _proposed(connection: Connection, found: table.StoredFile) -> Any:
    newest = latest(connection, found)
    if newest is None or newest.status != "proposed":
        raise SubmissionError(f"no mapping of {found.path!r} is waiting")
    return newest


def _header_rows(rows: list[Row], names: Mapping[str, str]) -> list[Row]:
    """The rows with each header row renamed, so that the layout's own rules apply."""
    renamed = []
    for row in rows:
        cells = [cell.strip() for cell in row.cells]
        present = {cell for cell in cells if cell}
        if set(names) <= present:
            renamed.append(Row(row.sheet, row.number, translated(cells, dict(names))))
        else:
            renamed.append(row)
    return renamed


def approve(
    engine: Engine,
    firm: str,
    submission_id: int,
    path: str,
    by: str = "person",
    who: str | None = None,
    why: str | None = None,
) -> dict[str, int]:
    """Apply the waiting mapping of a file. Returns the number of rows of each role."""
    with engine.begin() as connection:
        found = table.stored_file(connection, firm, submission_id, path)
        proposal = _proposed(connection, found)
        layout = layout_named(proposal.layout)
        names = {e["header"]: e["to"] for e in proposal.columns if e["to"] is not None}
        _required(layout, set(names.values()))
        stored = table.stored_rows(connection, found)
        rows = _header_rows([row for _, row in stored], names)
        roles = classify(layout, rows)
        if not any(role.role == "data" for role in roles):
            raise SubmissionError(f"with this mapping {path!r} has no data rows")
        filled = fill_down(layout, rows, roles)
        records = t.source_record.c
        connection.execute(
            update(t.source_record)
            .where(records.id == bindparam("record"))
            .values(
                role=bindparam("is"),
                role_reason=bindparam("why"),
                filled=bindparam("carried"),
                standardized=None,
            ),
            [
                {
                    "record": record,
                    "is": role.role,
                    "why": f"no {', '.join(fill.missing)} here or above in its block"
                    if fill.missing
                    else role.reason,
                    "carried": fill.values or None,
                }
                for (record, _), role, fill in zip(stored, roles, filled, strict=True)
            ],
        )
        c = t.column_mapping.c
        connection.execute(
            update(t.column_mapping)
            .where(
                c.firm_id == found.firm_id,
                c.submission_file_id == found.file_id,
                c.status == "approved",
            )
            .values(status="superseded")
        )
        connection.execute(
            update(t.column_mapping)
            .where(c.firm_id == found.firm_id, c.id == proposal.id)
            .values(status="approved", decided_at=func.now(), approved_by=by)
        )
        connection.execute(
            update(t.submission_file)
            .where(
                t.submission_file.c.firm_id == found.firm_id,
                t.submission_file.c.id == found.file_id,
            )
            .values(layout=layout.name)
        )
        decided_by = log.THRESHOLD if by == "threshold" else who
        _log(connection, found, submission_id, "mapping approved", layout.name, decided_by, why)
    counted: dict[str, int] = {}
    for role in roles:
        counted[role.role] = counted.get(role.role, 0) + 1
    return counted


def withdraw(
    engine: Engine,
    firm: str,
    submission_id: int,
    path: str,
    who: str | None = None,
    why: str | None = None,
) -> bool:
    """Take back an approved mapping: the file is unmapped again (E27-S2).

    Returns whether the model was built again without it.
    """
    with engine.begin() as connection:
        found = table.stored_file(connection, firm, submission_id, path)
        # One change of a firm at a time, as when its model is rebuilt (E14-S1).
        connection.execute(
            select(t.firm.c.id).where(t.firm.c.id == found.firm_id).with_for_update(key_share=True)
        )
        c = t.column_mapping.c
        layout = connection.execute(
            update(t.column_mapping)
            .where(
                c.firm_id == found.firm_id,
                c.submission_file_id == found.file_id,
                c.status == "approved",
            )
            .values(status="withdrawn", decided_at=func.now())
            .returning(c.layout)
        ).scalar_one_or_none()
        if layout is None:
            raise SubmissionError(f"no mapping of {path!r} is approved")
        # The rows go back to how intake stores a file no layout matched.
        r = t.source_record.c
        records = list(
            connection.execute(
                update(t.source_record)
                .where(r.firm_id == found.firm_id, r.submission_file_id == found.file_id)
                .values(
                    role=None,
                    role_reason=None,
                    filled=None,
                    standardized=None,
                    unused_reason=None,
                    repeat_of_id=None,
                )
                .returning(r.id)
            ).scalars()
        )
        connection.execute(
            update(t.submission_file)
            .where(
                t.submission_file.c.firm_id == found.firm_id,
                t.submission_file.c.id == found.file_id,
            )
            .values(layout=None)
        )
        forget_records(connection, found.firm_id, records)
        rebuilt = build_if_held(connection, found.firm_id, submission_id)
        _log(connection, found, submission_id, "mapping withdrawn", layout, who, why)
    return rebuilt


def reject(
    engine: Engine,
    firm: str,
    submission_id: int,
    path: str,
    who: str | None = None,
    why: str | None = None,
) -> None:
    with engine.begin() as connection:
        found = table.stored_file(connection, firm, submission_id, path)
        proposal = _proposed(connection, found)
        connection.execute(
            update(t.column_mapping)
            .where(
                t.column_mapping.c.firm_id == found.firm_id,
                t.column_mapping.c.id == proposal.id,
            )
            .values(status="rejected", decided_at=func.now())
        )
        _log(connection, found, submission_id, "mapping rejected", proposal.layout, who, why)


def overview(engine: Engine, firm: str, submission_id: int) -> list[Mapped]:
    """The files of a submission that no layout matched, and where each one's mapping stands."""
    with engine.connect() as connection:
        firm_id = firm_and_submission(connection, firm, submission_id)
        found = []
        for path in table.unmatched_files(connection, firm_id, submission_id):
            try:
                file = table.stored_file(connection, firm, submission_id, path)
            except SubmissionError:
                found.append(Mapped(path, None, "not stored"))
                continue
            newest = latest(connection, file)
            state = newest.status if newest else "unmapped"
            if newest and newest.approved_by == "threshold":
                state = "approved by threshold"
            found.append(Mapped(path, file.source, state, newest.layout if newest else None))
        return found
