"""Fill the common model from one submission's standardized rows (E12-S5).

Only exact keys connect rows: a household id, a contact id, an account number, a symbol. Nothing
is matched by name unless a person approved the match (E22-S2). Every stored fact gets a
``value_origin`` row naming the cell it
was taken from: the source record and the column (E13-S1). A cell of another source stating the
same fact is kept too, marked as not chosen (E13-S2). Building replaces the firm's model
entities.
"""

from __future__ import annotations

from collections.abc import Collection, Hashable, Iterable, Sequence
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any, NamedTuple

from sqlalchemy import Connection, Table, bindparam, delete, insert, select, update

from onboardkit.ingest.records import DataRow, data_rows
from onboardkit.model import tables as t

NO_KEY = "no usable key"
COPY = "repeats an earlier row and adds nothing"
DISAGREES = "disagrees with an earlier row about "  # followed by the columns
UNKNOWN_CONTACT = "the contact is not in the CRM contacts"

# Earlier layouts win when sources disagree about a fact; contacts come before their accounts.
LAYOUT_ORDER = (
    "custodian_accounts",
    "custodian_positions",
    "crm_contacts",
    "crm_linked_accounts",
    "book_of_business",
)
# Children first, so that nothing is deleted while something still points at it.
MODEL_TABLES: tuple[Table, ...] = (
    t.value_origin,
    t.alias,
    t.account_owner,
    t.holding,
    t.balance,
    t.security,
    t.account,
    t.client,
    t.household,
)


class SubmittedFileRows(NamedTuple):
    file_id: int
    path: str
    layout: str
    source_system_id: int
    as_of: tuple[date, int, str] | None  # the report date, its source record and its text


@dataclass(frozen=True)
class Unused:
    path: str
    sheet: str | None
    row_number: int
    reason: str
    record_id: int
    repeat_of: int | None = None  # the source record of the row this one repeats


Mention = tuple[int, str]  # a source record and a slot of its row, as matching names it


@dataclass(frozen=True)
class Decisions:
    """What a person said about pairs of mentions, approvals in the order they were given."""

    approved: Sequence[tuple[Mention, Mention]] = ()
    rejected: Sequence[tuple[Mention, Mention]] = ()
    # Matches at or above the firm's threshold, surest first. Joined after every approval.
    automatic: Sequence[tuple[Mention, Mention]] = ()


def grouped[Node: Hashable](
    pairs: Iterable[tuple[Node, Node]], apart: Collection[frozenset[Node]]
) -> dict[Node, list[Node]]:
    """Each paired node to the group it ends up in, joining the pairs in the order given.

    Two groups are not joined when ``apart`` holds any pair across them.
    """
    groups: dict[Node, list[Node]] = {}
    for left, right in pairs:
        first = groups.setdefault(left, [left])
        second = groups.setdefault(right, [right])
        if first is second or any(frozenset((a, b)) in apart for a in first for b in second):
            continue
        first += second
        for node in second:
            groups[node] = first
    return groups


@dataclass(frozen=True)
class Applied:
    contacts_combined: int = 0  # clients that went into another
    owners_added: int = 0
    left: int = 0  # approved pairs that changed nothing and could not
    by_threshold: tuple[tuple[Mention, Mention], ...] = ()  # automatic pairs acted on


@dataclass(frozen=True)
class Model:
    counts: dict[str, int]
    unused: tuple[Unused, ...]  # rows that created nothing, or lost a part of what they say
    applied: Applied = Applied()


class _Cell(NamedTuple):
    value: Any  # as stored by the standardize step
    record_id: int  # the row the text is written on
    original: str
    column: str | None  # None for the report date line, which is above the header
    system: int = 0  # the source system of its file


class _Origin(NamedTuple):
    fact: str
    cell: _Cell
    chosen: bool = True


@dataclass
class _Entity:
    facts: dict[str, Any] = field(default_factory=dict)
    links: dict[str, Hashable] = field(default_factory=dict)  # column to another entity's key
    origins: list[_Origin] = field(default_factory=list)
    systems: dict[str, int] = field(default_factory=dict)  # column to the source it came from

    def take(self, column: str, cell: _Cell | None, value: Any = None, fact: str = "") -> None:
        """Keep the first value offered for a column, and remember where it came from.

        Another source's cell for a column already filled is remembered as not chosen.
        """
        if cell is None:
            return
        value = cell.value if value is None else value
        if value is None:
            return
        if column not in self.facts:
            self.facts[column] = value
            self.systems[column] = cell.system
            self.origins.append(_Origin(fact or column, cell))
        elif column in self.systems and cell.system != self.systems[column]:
            self.origins.append(_Origin(fact or column, cell, chosen=False))

    def link(self, column: str, key: Hashable, cell: _Cell, fact: str) -> None:
        if column not in self.links:
            self.links[column] = key
            self.origins.append(_Origin(fact, cell))

    def absorb(self, other: _Entity) -> None:
        """Take in an entity that is the same thing. What this one says stays; the other's
        cells for the same facts are kept as not chosen."""
        had = {origin.fact for origin in self.origins if origin.chosen}
        self.facts = other.facts | self.facts
        self.links = other.links | self.links
        self.origins += [o._replace(chosen=o.chosen and o.fact not in had) for o in other.origins]


def _date(cell: _Cell | None) -> date | None:
    return date.fromisoformat(cell.value) if cell and cell.value else None


def _decimal(cell: _Cell | None) -> Decimal | None:
    return Decimal(cell.value) if cell and cell.value is not None else None


def _stated(file: SubmittedFileRows) -> _Cell | None:
    """The file's report date as a cell; it has no column."""
    if file.as_of is None:
        return None
    day, record_id, original = file.as_of
    return _Cell(day, record_id, original, None, file.source_system_id)


def _cells(
    row: DataRow, results: dict[str, Any], records: dict[int, int], system: int = 0
) -> dict[str, _Cell]:
    """A row's standardized cells. A filled-down value belongs to the row it is written on."""
    return {
        column: _Cell(
            result["value"],
            records[row.filled[column]] if column in row.filled else row.record_id,
            row.values[column],
            column,
            system,
        )
        # In the file's column order, which JSON storage does not keep.
        for column in row.values
        if (result := results.get(column)) is not None
    }


class _Builder:
    def __init__(self) -> None:
        self.households: dict[Hashable, _Entity] = {}
        self.clients: dict[Hashable, _Entity] = {}
        self.accounts: dict[Hashable, _Entity] = {}
        self.balances: dict[Hashable, _Entity] = {}
        self.securities: dict[Hashable, _Entity] = {}
        self.holdings: dict[Hashable, _Entity] = {}
        self.owners: dict[tuple[str, str], _Cell] = {}  # (account, contact)
        self.aliases: dict[tuple[str, Hashable, int, str], None] = {}  # an ordered set
        self.unused: list[Unused] = []
        # What the first row with each key said, and which row it was.
        self.first: dict[Hashable, tuple[int, dict[str, Any]]] = {}
        self.repeats: dict[int, int] = {}  # a repeating row to the first one
        # Where a mention can be found again: its contact, or its row's account and cells.
        self.contact_rows: dict[int, str] = {}
        self.account_rows: dict[int, tuple[str, dict[str, _Cell]]] = {}

    def repeat(
        self, key: Hashable, record_id: int, cells: dict[str, _Cell], *keys: str
    ) -> str | None:
        """Why a row with an already seen ``key`` is left out; ``None`` to use the row.

        The first row wins. A later one that disagrees with it, or adds nothing, is not used;
        one that only fills in what the first left empty is.
        """
        said = {
            column: cell.original.strip() if cell.value is None else cell.value
            for column, cell in cells.items()
            if column not in keys and cell.original.strip()
        }
        if key not in self.first:
            self.first[key] = (record_id, said)
            return None
        first_record, before = self.first[key]
        differ = [column for column in said if column in before and said[column] != before[column]]
        if not differ and said.keys() - before.keys():
            before.update(said)
            return None
        self.repeats[record_id] = first_record
        return DISAGREES + ", ".join(differ) if differ else COPY

    def alias(self, target: str, key: Hashable, system: int, cell: _Cell) -> None:
        self.aliases[target, key, system, cell.original.strip()] = None

    def account(self, number: _Cell, system: int) -> _Entity:
        entity = self.accounts.setdefault(number.value, _Entity())
        entity.take("account_number", number)
        self.alias("account", number.value, system, number)
        return entity

    def balance(
        self,
        file: SubmittedFileRows,
        number: _Cell,
        amount: _Cell | None,
        as_of: _Cell | None,  # its value is a date
    ) -> None:
        """One balance for each account and source; the first one reported stays."""
        key = (number.value, file.source_system_id)
        if amount is None or amount.value is None or key in self.balances:
            return
        entity = self.balances[key] = _Entity(facts={"source_system_id": file.source_system_id})
        entity.link("account_id", number.value, number, "account")
        entity.take("amount", amount, _decimal(amount))
        entity.take("as_of_date", as_of)

    def add(self, file: SubmittedFileRows, record_id: int, cells: dict[str, _Cell]) -> str | None:
        """Take what one row says; return why part of it could not be used."""
        system = file.source_system_id
        key = {name: cell for name, cell in cells.items() if cell.value is not None}
        if file.layout == "crm_contacts":
            return self._contact(record_id, cells, key, system)
        if file.layout == "custodian_positions":
            return self._position(file, record_id, cells, key)
        number = key.get(
            {"crm_linked_accounts": "account_number", "book_of_business": "AcctNo"}.get(
                file.layout, "Acct #"
            )
        )
        if number is None:
            return NO_KEY
        if file.layout != "crm_linked_accounts":
            self.account_rows[record_id] = (number.value, cells)
            seen = (file.layout, system, number.value)
            if reason := self.repeat(seen, record_id, cells, number.column or ""):
                return reason
        elif (owner := key.get("contact_id")) and owner.value in self.clients:
            seen = (file.layout, number.value, owner.value)
            if reason := self.repeat(seen, record_id, cells, "contact_id", "account_number"):
                return reason
        account = self.account(number, system)
        if file.layout == "custodian_accounts":
            account.take("type", key.get("Acct Type"))
            account.take("registration_title", key.get("Account Title"))
            account.take("status", key.get("Status"))
            account.take("open_date", key.get("Open Date"), _date(key.get("Open Date")))
            reported = key.get("Value As Of")
            as_of = None
            if reported and (day := _date(reported)):
                as_of = reported._replace(value=day)
            self.balance(file, number, key.get("Market Value"), as_of)
            return None
        if file.layout == "book_of_business":
            account.take("type", key.get("Type"))
            self.balance(file, number, key.get("Balance"), _stated(file))
            return None
        account.take("type", key.get("account_type"))
        contact = key.get("contact_id")
        if contact is None:
            return NO_KEY
        if contact.value not in self.clients:
            return UNKNOWN_CONTACT
        self.owners.setdefault((number.value, contact.value), contact)
        return None

    def _contact(
        self, record_id: int, row: dict[str, _Cell], cells: dict[str, _Cell], system: int
    ) -> str | None:
        contact = cells.get("contact_id")
        if contact is None:
            return NO_KEY
        self.contact_rows[record_id] = contact.value
        seen = ("contact", contact.value)
        if reason := self.repeat(seen, record_id, row, "contact_id"):
            return reason
        client = self.clients.setdefault(contact.value, _Entity())
        self.alias("client", contact.value, system, contact)
        for column, fact in (
            ("first_name", "first_name"),
            ("last_name", "last_name"),
            ("suffix", "suffix"),
            ("email", "email"),
            ("phone", "phone"),
            ("street", "address_street"),
            ("city", "address_city"),
            ("state", "address_state"),
            ("zip", "address_postal_code"),
            ("household_role", "household_role"),
        ):
            client.take(fact, cells.get(column))
        for column in ("date_of_birth", "client_since"):
            client.take(column, cells.get(column), _date(cells.get(column)))
        if household := cells.get("household_id"):
            entity = self.households.setdefault(household.value, _Entity())
            entity.take("name", cells.get("household_name"))
            entity.take("advisor", cells.get("advisor"))
            self.alias("household", household.value, system, household)
            client.link("household_id", household.value, household, "household")
        return None

    def _position(
        self,
        file: SubmittedFileRows,
        record_id: int,
        row: dict[str, _Cell],
        cells: dict[str, _Cell],
    ) -> str | None:
        number, symbol = cells.get("Acct #"), cells.get("Symbol")
        if number is None or symbol is None:
            return NO_KEY
        seen = ("position", file.source_system_id, number.value, symbol.value)
        if reason := self.repeat(seen, record_id, row, "Acct #", "Symbol"):
            return reason
        self.account(number, file.source_system_id)
        security = self.securities.setdefault(symbol.value, _Entity())
        security.take("identifier", symbol)
        security.take("description", cells.get("Security Description"))
        security.take("asset_class", cells.get("Asset Class"))
        self.alias("security", symbol.value, file.source_system_id, symbol)
        key = (number.value, symbol.value, file.source_system_id)
        if key not in self.holdings:
            self.holdings[key] = _Entity(facts={"source_system_id": file.source_system_id})
        holding = self.holdings[key]
        holding.link("account_id", number.value, number, "account")
        holding.link("security_id", symbol.value, symbol, "security")
        for column, fact in (("Quantity", "quantity"), ("Market Value", "value")):
            holding.take(fact, cells.get(column), _decimal(cells.get(column)))
        holding.take("as_of_date", cells.get("Price Date"), _date(cells.get("Price Date")))
        return None

    def _node(self, mention: Mention) -> Hashable | None:
        """What a mention stands for here; ``None`` for one a merge cannot act on."""
        record_id, slot = mention
        if slot == "contact":
            contact = self.contact_rows.get(record_id)
            return None if contact is None else ("contact", contact)
        if slot.startswith(("owner ", "adult ")) and record_id in self.account_rows:
            return ("row", record_id, slot)
        return None  # a household, or a row that gave no account

    def apply(self, decisions: Decisions) -> Applied:
        """Act on the approved and automatic pairs: one client for one person, and their accounts.

        Approvals are joined in the order given. Two groups are not joined when a person
        rejected any pair across them.
        """
        apart = {
            frozenset((self._node(left), self._node(right))) for left, right in decisions.rejected
        }
        given = [*decisions.approved, *decisions.automatic]
        pairs = [(self._node(left), self._node(right)) for left, right in given]
        groups: dict[Any, list[Any]] = grouped(
            [(a, b) for a, b in pairs if a is not None and b is not None], apart
        )

        order = {contact: place for place, contact in enumerate(self.clients)}
        into: dict[str, str] = {}  # a contact to the client it became part of
        added = 0
        acted: set[int] = set()  # groups that have a client to act on
        for group in {id(g): g for g in groups.values()}.values():
            contacts = sorted(
                (node[1] for node in group if node[0] == "contact" and node[1] in order),
                key=order.__getitem__,
            )
            if not contacts:
                continue
            acted.add(id(group))
            keep = contacts[0]
            for gone in contacts[1:]:
                self.clients[keep].absorb(self.clients.pop(gone))
                into[gone] = keep
            owners: dict[tuple[str, str], _Cell] = {}
            for (number, contact), cell in self.owners.items():
                owners.setdefault((number, into.get(contact, contact)), cell)
            self.owners = owners
            for node in group:
                if node[0] != "row" or not node[2].startswith("owner"):
                    continue  # a book adult is named on the row, not said to own its account
                _, record_id, slot = node
                number, cells = self.account_rows[record_id]
                written = f"Owner {slot[-1]}" if slot.startswith("owner") else "Household"
                stated = cells.get(written)
                if stated is not None and (number, keep) not in self.owners:
                    self.owners[number, keep] = stated
                    added += 1
        aliases = self.aliases
        self.aliases = {}
        for target, key, system, text in aliases:
            kept = into.get(str(key), key) if target == "client" else key
            self.aliases[target, kept, system, text] = None
        done = [
            a is not None and b is not None and groups[a] is groups[b] and id(groups[a]) in acted
            for a, b in pairs
        ]
        approvals = len(decisions.approved)
        automatic = zip(given[approvals:], done[approvals:], strict=True)
        return Applied(
            len(into),
            added,
            done[:approvals].count(False),
            tuple(pair for pair, did in automatic if did),
        )


def _insert(
    connection: Connection, table: Table, firm_id: int, rows: list[dict[str, Any]]
) -> list[int]:
    """Insert rows and return their ids in the same order."""
    if not rows:
        return []
    columns = {name for row in rows for name in row}
    values = [{name: row.get(name) for name in columns} | {"firm_id": firm_id} for row in rows]
    statement = insert(table).returning(table.c.id, sort_by_parameter_order=True)
    return list(connection.execute(statement, values).scalars())


def _origin_row(origin: _Origin, target: str, entity_id: int) -> dict[str, Any]:
    return {
        "source_record_id": origin.cell.record_id,
        "column_name": origin.cell.column,
        "fact": origin.fact,
        "original_value": origin.cell.original,
        "chosen": origin.chosen,
        f"{target}_id": entity_id,
    }


def _write(connection: Connection, firm_id: int, built: _Builder) -> dict[str, int]:
    ids: dict[str, dict[Hashable, int]] = {}
    links = {"household_id": "household", "account_id": "account", "security_id": "security"}
    origins: list[dict[str, Any]] = []
    for target, table, entities in (
        ("household", t.household, built.households),
        ("client", t.client, built.clients),
        ("account", t.account, built.accounts),
        ("security", t.security, built.securities),
        ("balance", t.balance, built.balances),
        ("holding", t.holding, built.holdings),
    ):
        rows = [
            entity.facts | {column: ids[links[column]][key] for column, key in entity.links.items()}
            for entity in entities.values()
        ]
        ids[target] = dict(zip(entities, _insert(connection, table, firm_id, rows), strict=True))
        origins += [
            _origin_row(origin, target, ids[target][key])
            for key, entity in entities.items()
            for origin in entity.origins
        ]
    owners = []
    for (number, contact), cell in built.owners.items():
        account_id = ids["account"][number]
        client_id = ids["client"][contact]
        owners.append({"firm_id": firm_id, "account_id": account_id, "client_id": client_id})
        origins.append(_origin_row(_Origin("owners", cell), "account", account_id))
    if owners:
        connection.execute(insert(t.account_owner), owners)
    aliases = [
        {"source_system_id": system, "source_key": text, f"{target}_id": ids[target][key]}
        for target, key, system, text in built.aliases
    ]
    _insert(connection, t.alias, firm_id, aliases)
    _insert(connection, t.value_origin, firm_id, origins)
    return {
        "households": len(built.households),
        "clients": len(built.clients),
        "accounts": len(built.accounts),
        "owners": len(owners),
        "balances": len(built.balances),
        "securities": len(built.securities),
        "holdings": len(built.holdings),
    }


def _record_unused(connection: Connection, firm_id: int, unused: list[Unused]) -> None:
    """Keep each reason on its row; reasons of an earlier build no longer hold."""
    records = t.source_record.c
    connection.execute(
        update(t.source_record)
        .where(records.firm_id == firm_id, records.unused_reason.is_not(None))
        .values(unused_reason=None, repeat_of_id=None)
    )
    if unused:
        connection.execute(
            update(t.source_record)
            .where(records.id == bindparam("record"))
            .values(unused_reason=bindparam("reason"), repeat_of_id=bindparam("first")),
            [{"record": u.record_id, "reason": u.reason, "first": u.repeat_of} for u in unused],
        )


def build_model(
    connection: Connection,
    firm_id: int,
    files: list[SubmittedFileRows],
    decisions: Decisions = Decisions(),
) -> Model:
    """Replace the firm's model entities with what ``files`` say."""
    built = _Builder()
    records = t.source_record.c
    for file in sorted(files, key=lambda f: (LAYOUT_ORDER.index(f.layout), f.path)):
        query = select(records.id, records.sheet, records.row_number, records.standardized).where(
            records.firm_id == firm_id, records.submission_file_id == file.file_id
        )
        results: dict[int, Any] = {}
        by_row: dict[str | None, dict[int, int]] = {}  # sheet to row number to source record
        for record_id, sheet, number, values in connection.execute(query):
            results[record_id] = values
            by_row.setdefault(sheet, {})[number] = record_id
        for row in data_rows(connection, firm_id, file.file_id):
            cells = _cells(row, results[row.record_id], by_row[row.sheet], file.source_system_id)
            if reason := built.add(file, row.record_id, cells):
                built.unused.append(
                    Unused(
                        file.path,
                        row.sheet,
                        row.row_number,
                        reason,
                        row.record_id,
                        built.repeats.get(row.record_id),
                    )
                )
    applied = built.apply(decisions)
    for table in MODEL_TABLES:
        connection.execute(delete(table).where(table.c.firm_id == firm_id))
    _record_unused(connection, firm_id, built.unused)
    return Model(_write(connection, firm_id, built), tuple(built.unused), applied)
