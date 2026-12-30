"""Submit a firm's folder of exports, and look at what was submitted.

The command line calls these; a later API can call the same code. Every read names the firm.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass, replace
from pathlib import Path

from sqlalchemy import Connection, Engine, func, insert, select
from sqlalchemy.dialects.postgresql import insert as postgresql_insert

from onboardkit.ingest.files import SubmissionError, SubmittedFile, fingerprint, scan
from onboardkit.ingest.load import load_file, source_system_id
from onboardkit.model import tables as t


@dataclass(frozen=True)
class FileResult:
    path: str
    source: str | None
    outcome: str
    rows: int
    detail: str
    roles: Mapping[str, int]  # rows per role; empty when the rows were not classified
    encoding: str | None  # how a text file was decoded


@dataclass(frozen=True)
class Submission:
    id: int
    firm: str
    files: tuple[FileResult, ...]
    new_firm: bool = False  # this submit created the firm

    @property
    def complete(self) -> bool:
        """Whether every file of the submission was loaded."""
        return all(f.outcome == "loaded" for f in self.files)


def _firm_name(name: str) -> str:
    if not name.strip():
        raise SubmissionError("the firm name is empty")
    return name.strip()


def _firm_id(connection: Connection, name: str) -> int:
    """The firm of that name, however it is cased or spaced."""
    found = connection.execute(
        select(t.firm.c.id).where(t.same_name(t.firm.c.name) == t.same_name(name))
    ).scalar()
    if found is None:
        raise SubmissionError(f"there is no firm named {name!r}")
    return int(found)


def find_firm(connection: Connection, firm: str) -> int:
    """The id of the firm of that name."""
    return _firm_id(connection, _firm_name(firm))


def firm_and_submission(connection: Connection, firm: str, submission_id: int) -> int:
    """The firm's id, after checking that the submission is one of that firm's."""
    name = _firm_name(firm)
    firm_id = _firm_id(connection, name)
    found = connection.execute(
        select(t.submission.c.id).where(
            t.submission.c.firm_id == firm_id, t.submission.c.id == submission_id
        )
    ).scalar()
    if found is None:
        raise SubmissionError(f"firm {name!r} has no submission {submission_id}")
    return firm_id


def _store_file(
    connection: Connection, folder: Path, found: SubmittedFile, firm_id: int, submission_id: int
) -> None:
    source_id = source_system_id(connection, firm_id, found.source) if found.source else None
    file_id = int(
        connection.execute(
            insert(t.submission_file)
            .values(
                firm_id=firm_id,
                submission_id=submission_id,
                path=found.path,
                sha256=found.sha256,
                size_bytes=found.size_bytes,
                source_system_id=source_id,
                layout=found.layout,
                outcome=found.problem or "pending",
                detail=found.detail or None,
            )
            .returning(t.submission_file.c.id)
        ).scalar_one()
    )
    if found.problem is None and source_id is not None:
        load_file(
            connection,
            folder / found.path,
            file=found.path,
            firm_id=firm_id,
            source_id=source_id,
            submission_file_id=file_id,
            layout=found.layout,
        )


def submit(
    engine: Engine, folder: Path, firm: str, sources: Mapping[str, str] | None = None
) -> tuple[Submission, bool]:
    """Submit ``folder`` for ``firm`` in one transaction.

    Returns the submission and whether it is new: the same files with the same contents and
    sources, submitted again for the same firm, change nothing.
    """
    name = _firm_name(firm)
    files = scan(folder, sources)
    print_of_files = fingerprint(files)
    with engine.begin() as connection:
        new_firm = connection.execute(
            postgresql_insert(t.firm)
            .values(name=name)
            .on_conflict_do_nothing()
            .returning(t.firm.c.id)
        ).scalar()
        firm_id = _firm_id(connection, name)
        created = connection.execute(
            postgresql_insert(t.submission)
            .values(firm_id=firm_id, fingerprint=print_of_files)
            .on_conflict_do_nothing()
            .returning(t.submission.c.id)
        ).scalar()
        if created is None:
            existing = connection.execute(
                select(t.submission.c.id).where(
                    t.submission.c.firm_id == firm_id,
                    t.submission.c.fingerprint == print_of_files,
                )
            ).scalar_one()
            return _read(connection, firm_id, int(existing)), False
        for found in files:
            _store_file(connection, folder, found, firm_id, int(created))
        submission = _read(connection, firm_id, int(created))
        return replace(submission, new_firm=new_firm is not None), True


def _read(connection: Connection, firm_id: int, submission_id: int) -> Submission:
    # The firm's name as it was first written, not as it was typed now.
    firm = connection.execute(select(t.firm.c.name).where(t.firm.c.id == firm_id)).scalar_one()
    firm_and_submission(connection, firm, submission_id)
    files, systems, records = t.submission_file, t.source_system, t.source_record
    rows = (
        select(func.count())
        .where(records.c.firm_id == firm_id, records.c.submission_file_id == files.c.id)
        .scalar_subquery()
    )
    query = (
        select(
            files.c.path, systems.c.kind, files.c.outcome, rows, files.c.detail, files.c.encoding
        )
        .select_from(files.outerjoin(systems, systems.c.id == files.c.source_system_id))
        .where(files.c.firm_id == firm_id, files.c.submission_id == submission_id)
    )
    role_counts = (
        select(files.c.path, records.c.role, func.count())
        .select_from(records.join(files, files.c.id == records.c.submission_file_id))
        .where(
            records.c.firm_id == firm_id,
            files.c.submission_id == submission_id,
            records.c.role.is_not(None),
        )
        .group_by(files.c.path, records.c.role)
    )
    roles: dict[str, dict[str, int]] = defaultdict(dict)
    for path, role, count in connection.execute(role_counts):
        roles[path][role] = int(count)
    results = [
        FileResult(path, kind, outcome, int(count), detail or "", roles.get(path, {}), encoding)
        for path, kind, outcome, count, detail, encoding in connection.execute(query)
    ]
    return Submission(submission_id, firm, tuple(sorted(results, key=lambda r: r.path)))


def show_submission(engine: Engine, firm: str, submission_id: int) -> Submission:
    name = _firm_name(firm)
    with engine.connect() as connection:
        return _read(connection, _firm_id(connection, name), submission_id)


def list_submissions(engine: Engine, firm: str) -> list[Submission]:
    name = _firm_name(firm)
    with engine.connect() as connection:
        firm_id = _firm_id(connection, name)
        ids = connection.execute(
            select(t.submission.c.id)
            .where(t.submission.c.firm_id == firm_id)
            .order_by(t.submission.c.id)
        ).scalars()
        return [_read(connection, firm_id, int(i)) for i in ids.all()]


def list_firms(engine: Engine) -> list[tuple[str, int]]:
    """Every firm's name and number of submissions, by name."""
    firm, submission = t.firm.c, t.submission.c
    query = (
        select(firm.name, func.count(submission.id))
        .select_from(t.firm.outerjoin(t.submission, submission.firm_id == firm.id))
        .group_by(firm.id)
        .order_by(t.same_name(firm.name))
    )
    with engine.connect() as connection:
        return [(name, int(count)) for name, count in connection.execute(query)]


def firm_of(connection: Connection, firm: str) -> int:
    """The id of a firm named by a person."""
    return _firm_id(connection, _firm_name(firm))


def latest_matched(connection: Connection, firm: str) -> int:
    """The firm's latest submission that has matching candidates."""
    name = _firm_name(firm)
    c = t.match_candidate.c
    found = connection.execute(
        select(func.max(c.submission_id)).where(c.firm_id == _firm_id(connection, name))
    ).scalar()
    if found is None:
        raise SubmissionError(f"nothing has been matched for firm {name!r}; run `onboardkit match`")
    return int(found)
