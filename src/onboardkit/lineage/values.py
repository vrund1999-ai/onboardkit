"""List where the values of one account, client, household or security came from (E13-S2).

The thing is named the way any source names it. Every read is limited to one firm.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sqlalchemy import Connection, Engine, Table, func, select

from onboardkit.ingest.files import SubmissionError
from onboardkit.ingest.submit import find_firm
from onboardkit.model import tables as t
from onboardkit.standardize.identifiers import account_number, account_shape, source_key

KINDS: dict[str, Table] = {
    "account": t.account,
    "client": t.client,
    "household": t.household,
    "security": t.security,
}


@dataclass(frozen=True)
class Origin:
    subject: str  # "account", "balance (custodian)", "holding VTI (custodian)"
    fact: str
    value: str  # the clean value the model holds
    original: str
    chosen: bool  # False: this cell also states the fact, but another source's was taken
    source: str
    file: str
    sheet: str | None
    row_number: int
    column: str | None  # None for the report date line above the header


@dataclass(frozen=True)
class Trace:
    kind: str
    key: str  # as asked
    origins: tuple[Origin, ...]  # a chosen origin comes before the others of its fact


def trace_value(engine: Engine, firm: str, kind: str, key: str, fact: str | None = None) -> Trace:
    """Every origin of the ``kind`` that ``firm``'s sources call ``key``."""
    if kind not in KINDS:
        raise SubmissionError(f"trace one of {', '.join(KINDS)}, not {kind!r}")
    with engine.connect() as connection:
        firm_id = find_firm(connection, firm)
        found = _find(connection, firm_id, kind, key)
        if not found:
            raise SubmissionError(f"{firm.strip()!r} has no {kind} known as {key!r}")
        origins = [o for entity in found for o in _origins(connection, firm_id, kind, entity)]
    if fact:
        known = sorted({o.fact for o in origins})
        origins = [o for o in origins if o.fact == fact]
        if not origins:
            raise SubmissionError(f"no {fact!r} here; the facts are {', '.join(known)}")
    return Trace(kind, key, tuple(origins))


def _find(connection: Connection, firm_id: int, kind: str, key: str) -> list[int]:
    """The ids of what ``key`` names, looked up through every source's alias for it."""
    alias, column = t.alias.c, t.alias.c[f"{kind}_id"]
    written = {key.strip(), source_key(key).value or ""}
    if kind == "account":
        account = t.account.c
        numbers = connection.execute(
            select(account.account_number).where(account.firm_id == firm_id)
        ).scalars()
        number = account_number(key, account_shape(n for n in numbers if n)).value
        if number:
            written.add(number)
            found = connection.execute(
                select(account.id).where(
                    account.firm_id == firm_id, account.account_number == number
                )
            ).scalars()
            if ids := list(found):
                return ids
    query = select(column).where(alias.firm_id == firm_id, column.is_not(None)).distinct()
    ids = list(connection.execute(query.where(alias.source_key.in_(written))).scalars())
    if ids:
        return ids
    upper = {text.upper() for text in written}
    return list(connection.execute(query.where(func.upper(alias.source_key).in_(upper))).scalars())


def rows_by_id(connection: Connection, table: Table, firm_id: int) -> dict[int, Any]:
    return {
        row.id: row for row in connection.execute(select(table).where(table.c.firm_id == firm_id))
    }


def client_name(client: Any) -> str:
    return " ".join(part for part in (client.first_name, client.last_name, client.suffix) if part)


def _subjects(
    connection: Connection, firm_id: int, kind: str, entity_id: int
) -> list[tuple[str, str, Any]]:
    """(subject, the value_origin target, the stored row): the entity, then what hangs on it."""
    entity = rows_by_id(connection, KINDS[kind], firm_id)[entity_id]
    subjects = [(kind, kind, entity)]
    if kind != "account":
        return subjects
    systems = rows_by_id(connection, t.source_system, firm_id)
    securities = rows_by_id(connection, t.security, firm_id)
    for row in rows_by_id(connection, t.balance, firm_id).values():
        if row.account_id == entity_id:
            source = systems[row.source_system_id].kind
            subjects.append((f"balance ({source})", "balance", row))
    holdings = [
        row
        for row in rows_by_id(connection, t.holding, firm_id).values()
        if row.account_id == entity_id
    ]
    for row in sorted(holdings, key=lambda h: securities[h.security_id].identifier or ""):
        symbol = securities[row.security_id].identifier
        source = systems[row.source_system_id].kind
        subjects.append((f"holding {symbol} ({source})", "holding", row))
    return subjects


def _origins(connection: Connection, firm_id: int, kind: str, entity_id: int) -> list[Origin]:
    o, records, systems = t.value_origin.c, t.source_record.c, t.source_system.c
    households = rows_by_id(connection, t.household, firm_id)
    accounts = rows_by_id(connection, t.account, firm_id)
    securities = rows_by_id(connection, t.security, firm_id)
    clients = rows_by_id(connection, t.client, firm_id)
    contacts = {
        row.source_key: clients[row.client_id]
        for row in connection.execute(
            select(t.alias.c.source_key, t.alias.c.client_id).where(
                t.alias.c.firm_id == firm_id, t.alias.c.client_id.is_not(None)
            )
        )
    }
    found = []
    for subject, target, entity in _subjects(connection, firm_id, kind, entity_id):
        query = (
            select(
                o.fact,
                o.original_value,
                o.chosen,
                o.column_name,
                records.file,
                records.sheet,
                records.row_number,
                t.source_system.c.kind,
            )
            .select_from(
                t.value_origin.join(t.source_record, records.id == o.source_record_id).join(
                    t.source_system, systems.id == records.source_system_id
                )
            )
            .where(o.firm_id == firm_id, o[f"{target}_id"] == entity.id)
            .order_by(o.fact, o.chosen.desc(), records.file, records.sheet, records.row_number)
        )
        for row in connection.execute(query):
            if row.fact == "owners":
                # An approved match cites the name as written, not a contact id (E22-S2).
                said = row.original_value.strip()
                value = client_name(contacts[said]) if said in contacts else said
            elif row.fact == "household":
                value = households[entity.household_id].name or ""
            elif row.fact == "account":
                value = accounts[entity.account_id].account_number
            elif row.fact == "security":
                value = securities[entity.security_id].identifier
            else:
                value = str(getattr(entity, row.fact))
            found.append(
                Origin(
                    subject,
                    row.fact,
                    value,
                    row.original_value,
                    row.chosen,
                    row.kind,
                    row.file,
                    row.sheet,
                    row.row_number,
                    row.column_name,
                )
            )
    return found
