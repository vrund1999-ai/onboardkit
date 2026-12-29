"""Rows and lineage against the answer key (E16-S1).

A row is lost when the answer key has it and the pipeline does not. A fact is misplaced when the
row it cites does not stand for the thing it is on. Which thing that is comes from the keys the
sources use for it, so two records of one person are not an error: merging them is matching (M2).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sqlalchemy import Connection, Engine, Table, select

from onboardkit.evaluate.answers import STALE, AnswerKey, Place, read_answer_key
from onboardkit.ingest.files import SubmissionError
from onboardkit.lineage.rows import place
from onboardkit.model import tables as t
from onboardkit.report.rows import model_firm

# The model's columns that hold a fact, with the name its origin gives it.
FACTS: dict[str, tuple[Table, dict[str, str]]] = {
    "household": (t.household, {"name": "name", "advisor": "advisor"}),
    "client": (
        t.client,
        {
            column: column
            for column in (
                "first_name",
                "last_name",
                "suffix",
                "date_of_birth",
                "email",
                "phone",
                "address_street",
                "address_city",
                "address_state",
                "address_postal_code",
                "tax_id_last4",
                "household_role",
                "client_since",
            )
        }
        | {"household_id": "household"},
    ),
    "account": (
        t.account,
        {
            column: column
            for column in ("account_number", "type", "registration_title", "status", "open_date")
        },
    ),
    "balance": (
        t.balance,
        {"account_id": "account", "amount": "amount", "as_of_date": "as_of_date"},
    ),
    "security": (
        t.security,
        {column: column for column in ("identifier", "description", "asset_class")},
    ),
    "holding": (
        t.holding,
        {
            "account_id": "account",
            "security_id": "security",
            "quantity": "quantity",
            "value": "value",
            "as_of_date": "as_of_date",
        },
    ),
}
KEYED = ("household", "client", "account", "security")  # things a source has a key for


@dataclass(frozen=True)
class RowsAndLineage:
    firm: str
    submission_id: int
    rows_expected: int
    lost: tuple[str, ...]  # in the answer key, and not loaded as it should be
    unknown: tuple[str, ...]  # read as data, and not in the answer key
    citations: int  # origins and account owners checked
    misplaced: tuple[str, ...]
    facts: int
    uncited: tuple[str, ...]


@dataclass(frozen=True)
class _Record:
    at: Place
    role: str | None
    source: str

    @property
    def where(self) -> str:
        file, sheet, number = self.at
        return place(file, sheet or None, number)


def _records(connection: Connection, firm_id: int, submission_id: int) -> dict[int, _Record]:
    r, f, s = t.source_record.c, t.submission_file.c, t.source_system.c
    query = (
        select(r.id, r.file, r.sheet, r.row_number, r.role, s.kind)
        .join_from(t.source_record, t.submission_file, f.id == r.submission_file_id)
        .join(t.source_system, s.id == r.source_system_id)
        .where(r.firm_id == firm_id, f.submission_id == submission_id)
        .order_by(r.id)
    )
    return {
        record_id: _Record((file, sheet or "", number), role, kind)
        for record_id, file, sheet, number, role, kind in connection.execute(query)
    }


def _require_exports_of(
    connection: Connection, firm_id: int, submission_id: int, key: AnswerKey, dataset: Path
) -> None:
    f = t.submission_file.c
    query = select(f.path, f.sha256).where(f.firm_id == firm_id, f.submission_id == submission_id)
    submitted = {path: sha256 for path, sha256 in connection.execute(query)}
    if submitted == key.exports:
        return
    differ = sorted(
        path
        for path in submitted.keys() | key.exports.keys()
        if submitted.get(path) != key.exports.get(path)
    )
    raise SubmissionError(
        f"submission {submission_id} is not the exports of {dataset.name}: "
        f"{', '.join(differ)} differ"
    )


def _rows(records: dict[int, _Record], key: AnswerKey) -> tuple[list[str], list[str]]:
    """Rows of the answer key that were lost, and data rows it does not have."""
    loaded = {record.at: record for record in records.values()}
    lost = []
    for at, row in key.rows.items():
        wanted = "ignored" if row.archived else "data"
        record = loaded.get(at)
        if record is None:
            lost.append(f"{place(at[0], at[1] or None, at[2])}: not loaded")
        elif record.role != wanted:
            lost.append(f"{record.where}: read as {record.role or 'unclassified'}, not {wanted}")
    unknown = [
        record.where
        for record in records.values()
        if record.role == "data" and record.at not in key.rows
    ]
    return lost, unknown


class _Model:
    """The firm's model, with the true things each entity's keys name."""

    def __init__(self, connection: Connection, firm_id: int, key: AnswerKey) -> None:
        def all_of(table: Table) -> list[Any]:
            query = select(table).where(table.c.firm_id == firm_id)
            return list(connection.execute(query.order_by(*table.primary_key)).mappings())

        self.entities = {
            kind: {row["id"]: row for row in all_of(table)} for kind, (table, _) in FACTS.items()
        }
        self.owners = all_of(t.account_owner)
        self.origins = connection.execute(
            select(t.value_origin)
            .where(t.value_origin.c.firm_id == firm_id)
            .order_by(t.value_origin.c.id)
        ).mappings().all()  # fmt: skip
        systems = t.source_system.c
        self.source = dict(
            connection.execute(
                select(systems.id, systems.kind).where(systems.firm_id == firm_id)
            ).all()
        )
        self.names: dict[tuple[str, int], str] = {}
        self.things: dict[tuple[str, int], set[str]] = {}
        a = t.alias.c
        for alias in connection.execute(
            select(t.alias).where(a.firm_id == firm_id).order_by(a.id)
        ).mappings():
            for kind in KEYED:
                if (entity := alias[f"{kind}_id"]) is not None:
                    text = alias["source_key"]
                    self.names.setdefault((kind, entity), f"{kind} {text}")
                    found = key.keys.get((self.source[alias["source_system_id"]], kind, text))
                    self.things.setdefault((kind, entity), set()).update(found or ())

    def identity(self, kind: str, entity: int) -> set[str]:
        """The true things the entity's keys name; a stale listing gives way to the real one."""
        found = self.things.get((kind, entity), set())
        return {thing for thing in found if not thing.startswith(STALE)} or found

    def name(self, kind: str, entity: int) -> str:
        if kind in KEYED:
            return self.names.get((kind, entity), f"{kind} without a key")
        row = self.entities[kind][entity]
        named = f"{kind} of {self.name('account', row['account_id'])}"
        if kind == "holding":
            named += f", {self.name('security', row['security_id'])}"
        return f"{named} from the {self.source[row['source_system_id']]}"

    def must_stand_for(self, kind: str, entity: int) -> list[tuple[str, int]]:
        """What a row cited by this entity has to stand for."""
        if kind in KEYED:
            return [(kind, entity)]
        row = self.entities[kind][entity]
        needed = [("account", row["account_id"])]
        return needed + ([("security", row["security_id"])] if kind == "holding" else [])


def _lineage(model: _Model, records: dict[int, _Record], key: AnswerKey) -> tuple[int, list[str]]:
    misplaced = []
    for kind, entity in sorted(model.things):
        identity = model.identity(kind, entity)
        if not identity:
            misplaced.append(f"{model.name(kind, entity)}: the answer key knows no such {kind}")
        elif len(identity) > 1:
            misplaced.append(f"{model.name(kind, entity)}: keys of {len(identity)} different ones")

    for origin in model.origins:
        target = next(kind for kind in FACTS if origin[f"{kind}_id"] is not None)
        entity = origin[f"{target}_id"]
        record = records.get(origin["source_record_id"])
        cites = f"{model.name(target, entity)}, {origin['fact']}"
        if record is None:
            misplaced.append(f"{cites}: cites a row of another submission")
            continue
        row = key.rows.get(record.at)
        source = model.entities[target][entity].get("source_system_id")
        if source is not None and model.source[source] != record.source:
            misplaced.append(f"{cites}: cites {record.where}, of another source")
        elif origin["column_name"] is None:  # the report date line, above the header
            if record.role != "preamble":
                misplaced.append(f"{cites}: cites {record.where}, which is not a report date line")
        elif row is None:
            misplaced.append(f"{cites}: cites {record.where}, which the answer key does not have")
        else:
            needed = model.must_stand_for(target, entity)
            if origin["fact"] == "household" and target == "client":
                needed.append(("household", model.entities["client"][entity]["household_id"]))
            for thing, identifier in needed:
                # Every thing its keys name, so that a stale row fits the key it lists.
                if not model.things.get((thing, identifier), set()) & row.stands_for[thing]:
                    misplaced.append(
                        f"{cites}: cites {record.where}, which is about another {thing}"
                    )

    for owner in model.owners:
        account, client = owner["account_id"], owner["client_id"]
        people = frozenset().union(
            *(key.owners.get(thing, frozenset()) for thing in model.identity("account", account))
        )
        if not model.identity("client", client) & people:
            misplaced.append(
                f"{model.name('account', account)}: {model.name('client', client)} does not own it"
            )
    return len(model.origins) + len(model.owners), misplaced


def _uncited(model: _Model) -> tuple[int, list[str]]:
    """Facts of the model that no chosen origin stands behind."""
    cited = {
        (kind, origin[f"{kind}_id"], origin["fact"])
        for origin in model.origins
        if origin["chosen"]
        for kind in FACTS
        if origin[f"{kind}_id"] is not None
    }
    facts, uncited = 0, []
    for kind, (_, columns) in FACTS.items():
        for entity, row in model.entities[kind].items():
            for column, fact in columns.items():
                if row[column] is None:
                    continue
                facts += 1
                if (kind, entity, fact) not in cited:
                    uncited.append(f"{model.name(kind, entity)}, {fact}: no row is cited")
    return facts, uncited


def check_rows_and_lineage(
    engine: Engine, firm: str, submission_id: int, dataset: Path
) -> RowsAndLineage:
    """Compare a standardized submission of a dataset's exports with the dataset's answer key."""
    key = read_answer_key(dataset)
    with engine.connect() as connection:
        firm_id, name = model_firm(connection, firm, submission_id)
        _require_exports_of(connection, firm_id, submission_id, key, dataset)
        records = _records(connection, firm_id, submission_id)
        model = _Model(connection, firm_id, key)
    lost, unknown = _rows(records, key)
    citations, misplaced = _lineage(model, records, key)
    facts, uncited = _uncited(model)
    return RowsAndLineage(
        name,
        submission_id,
        len(key.rows),
        tuple(lost),
        tuple(unknown),
        citations,
        tuple(misplaced),
        facts,
        tuple(uncited),
    )
