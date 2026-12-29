"""What a person has to look at in one submission (E15-S2).

Changed and flagged values, required facts the model lacks, and keys a source uses twice. Returns
plain objects. Every read is limited to one firm.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

from sqlalchemy import Connection, Engine, Table, and_, or_, select

from onboardkit.ingest.records import data_rows
from onboardkit.lineage.rows import place
from onboardkit.lineage.values import client_name, rows_by_id
from onboardkit.model import tables as t
from onboardkit.model.entities import REQUIRED
from onboardkit.report.rows import model_firm
from onboardkit.standardize.build import COPY

MEANINGS = {
    "unreadable": "could not be read, so there is no clean value",
    "ambiguous_date": "day and month could be either way round",
    "day_first": "read as day, then month",
    "two_digit_year": "the century of the year was chosen",
    "approximate": "written as approximate",
    "rounded": "digits were lost in rounding",
    "padded": "missing leading zeros were restored",
    "unknown_category": "not one of the known choices, so there is no clean value",
    "imprecise": "does not say which kind",
    "unsplit": "the address could not be split into its parts",
    "recased": "capital letters were changed and may be wrong",
    "unknown_suffix": "not a known name suffix",
    "order_assumed": "which name is first and which last was assumed",
}


@dataclass(frozen=True)
class Changed:
    file: str
    column: str
    count: int


@dataclass(frozen=True)
class FlaggedValue:
    file: str
    sheet: str | None
    row_number: int
    column: str
    original: str
    flags: tuple[str, ...]


@dataclass(frozen=True)
class Missing:
    entity: str  # "account"
    fact: str  # "type", or "quantity or value"
    thing: str  # which one: "account MC100001"
    where: str | None  # a row it was built from


@dataclass(frozen=True)
class Repeat:
    where: str
    first: str  # the row whose key it repeats
    reason: str
    copy: bool  # adds nothing; otherwise the two disagree


@dataclass(frozen=True)
class Attention:
    changed: tuple[Changed, ...]
    flagged: tuple[FlaggedValue, ...]  # each value once, those with the rarest flags first
    flag_counts: tuple[tuple[str, int], ...]  # flag and number of values, rarest first
    missing: tuple[Missing, ...]
    repeats: tuple[Repeat, ...]


def report_attention(engine: Engine, firm: str, submission_id: int) -> Attention:
    """What needs a person in the submission the firm's model was built from."""
    with engine.connect() as connection:
        firm_id, _ = model_firm(connection, firm, submission_id)
        changed, flagged = _values(connection, firm_id, submission_id)
        counts = Counter(flag for value in flagged for flag in value.flags)
        flagged.sort(
            key=lambda v: (
                min(counts[flag] for flag in v.flags),
                v.file,
                v.sheet or "",
                v.row_number,
                v.column,
            )
        )
        return Attention(
            tuple(changed),
            tuple(flagged),
            tuple(sorted(counts.items(), key=lambda item: (item[1], item[0]))),
            tuple(_missing(connection, firm_id)),
            tuple(_repeats(connection, firm_id, submission_id)),
        )


def _values(
    connection: Connection, firm_id: int, submission_id: int
) -> tuple[list[Changed], list[FlaggedValue]]:
    f, r = t.submission_file.c, t.source_record.c
    files = connection.execute(
        select(f.id, f.path)
        .where(f.firm_id == firm_id, f.submission_id == submission_id)
        .order_by(f.path)
    ).all()
    changed: list[Changed] = []
    flagged: list[FlaggedValue] = []
    for file in files:
        results = {
            record: values
            for record, values in connection.execute(
                select(r.id, r.standardized).where(
                    r.firm_id == firm_id,
                    r.submission_file_id == file.id,
                    r.standardized.is_not(None),
                )
            )
        }
        if not results:
            continue
        counted: Counter[str] = Counter()
        for row in data_rows(connection, firm_id, file.id):
            for column, text in row.values.items():
                result = results.get(row.record_id, {}).get(column)
                if result is None:
                    continue
                counted[column] += bool(result["changed"])
                if result["flags"]:
                    flagged.append(
                        FlaggedValue(
                            file.path,
                            row.sheet,
                            row.row_number,
                            column,
                            text,
                            tuple(result["flags"]),
                        )
                    )
        changed += [Changed(file.path, column, n) for column, n in counted.items() if n]
    return changed, flagged


def _missing(connection: Connection, firm_id: int) -> list[Missing]:
    """Every required fact that a thing in the model lacks."""
    accounts = rows_by_id(connection, t.account, firm_id)
    securities = rows_by_id(connection, t.security, firm_id)

    def held(row: object) -> str:
        return f"account {accounts[row.account_id].account_number}"  # type: ignore[attr-defined]

    kinds: tuple[tuple[str, Table], ...] = (
        ("household", t.household),
        ("client", t.client),
        ("account", t.account),
        ("security", t.security),
        ("balance", t.balance),
        ("holding", t.holding),
    )
    found = []
    for entity, table in kinds:
        for names in REQUIRED[entity]:
            columns = [table.c[name] for name in names if name in table.c]
            if not columns:  # a reference such as "source", which the database requires
                continue
            query = select(table).where(
                table.c.firm_id == firm_id, and_(*(column.is_(None) for column in columns))
            )
            for row in connection.execute(query.order_by(table.c.id)):
                if entity == "client":
                    thing = f"client {client_name(row)}".rstrip()
                elif entity == "household":
                    thing = f"household {row.name or _key(connection, firm_id, entity, row.id)}"
                elif entity == "account":
                    thing = f"account {row.account_number}"
                elif entity == "security":
                    thing = f"security {row.identifier}"
                elif entity == "balance":
                    thing = f"balance of {held(row)}"
                else:
                    thing = f"holding {securities[row.security_id].identifier} in {held(row)}"
                where = _built_from(connection, firm_id, entity, row.id)
                found.append(Missing(entity, " or ".join(names), thing, where))
    return found


def _key(connection: Connection, firm_id: int, entity: str, entity_id: int) -> str:
    """What a source calls the thing."""
    a = t.alias.c
    query = select(a.source_key).where(a.firm_id == firm_id, a[f"{entity}_id"] == entity_id)
    return str(connection.execute(query.order_by(a.id).limit(1)).scalar_one())


def _built_from(connection: Connection, firm_id: int, entity: str, entity_id: int) -> str | None:
    o, r, c = t.value_origin.c, t.source_record.c, t.client.c
    theirs = o[f"{entity}_id"] == entity_id
    if entity == "household":  # a nameless one is known only from the people in it
        members = select(c.id).where(c.firm_id == firm_id, c.household_id == entity_id)
        theirs = or_(theirs, and_(o.client_id.in_(members), o.fact == "household"))
    found = connection.execute(
        select(r.file, r.sheet, r.row_number)
        .join_from(t.value_origin, t.source_record, r.id == o.source_record_id)
        .where(o.firm_id == firm_id, theirs)
        .order_by(o.id)
        .limit(1)
    ).one_or_none()
    return place(*found) if found else None


def _repeats(connection: Connection, firm_id: int, submission_id: int) -> list[Repeat]:
    r, f = t.source_record.c, t.submission_file.c
    first = t.source_record.alias("first_row")
    query = (
        select(
            r.file,
            r.sheet,
            r.row_number,
            first.c.file,
            first.c.sheet,
            first.c.row_number,
            r.unused_reason,
        )
        .select_from(
            t.source_record.join(t.submission_file, f.id == r.submission_file_id).join(
                first, and_(first.c.id == r.repeat_of_id, first.c.firm_id == r.firm_id)
            )
        )
        .where(r.firm_id == firm_id, f.submission_id == submission_id)
        .order_by(r.file, r.id)
    )
    return [
        Repeat(place(*row[:3]), place(*row[3:6]), row[6], row[6] == COPY)
        for row in connection.execute(query)
    ]
