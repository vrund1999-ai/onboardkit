"""Fill the common model from one submission's standardized rows (E12-S5).

Only exact keys connect rows: a household id, a contact id, an account number, a symbol. Nothing
is matched by name; that is M2. Every stored fact gets a ``value_origin`` row pointing at the
source record it was taken from. Building replaces the firm's model entities.
"""

from __future__ import annotations

from collections.abc import Hashable
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any, NamedTuple

from sqlalchemy import Connection, Table, delete, insert, select

from onboardkit.ingest.records import data_rows
from onboardkit.model import tables as t

NO_KEY = "no usable key"
REPEATED = "repeats an account or position already taken"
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


@dataclass(frozen=True)
class Model:
    counts: dict[str, int]
    unused: tuple[Unused, ...]  # rows that created nothing, or lost a part of what they say


class _Cell(NamedTuple):
    value: Any  # as stored by the standardize step
    record_id: int
    original: str


@dataclass
class _Entity:
    facts: dict[str, Any] = field(default_factory=dict)
    links: dict[str, Hashable] = field(default_factory=dict)  # column to another entity's key
    origins: list[tuple[str, int, str]] = field(default_factory=list)  # fact, record, original

    def take(self, column: str, cell: _Cell | None, value: Any = None, fact: str = "") -> None:
        """Keep the first value offered for a column, and remember where it came from."""
        if cell is None or column in self.facts:
            return
        value = cell.value if value is None else value
        if value is None:
            return
        self.facts[column] = value
        self.origins.append((fact or column, cell.record_id, cell.original))

    def link(self, column: str, key: Hashable, cell: _Cell, fact: str) -> None:
        if column not in self.links:
            self.links[column] = key
            self.origins.append((fact, cell.record_id, cell.original))


def _date(cell: _Cell | None) -> date | None:
    return date.fromisoformat(cell.value) if cell and cell.value else None


def _decimal(cell: _Cell | None) -> Decimal | None:
    return Decimal(cell.value) if cell and cell.value is not None else None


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
        number: str,
        amount: _Cell | None,
        as_of: tuple[date, int, str] | None,
    ) -> bool:
        """``False`` when this source already reported the account."""
        if amount is None or amount.value is None:
            return True
        key = (number, file.source_system_id)
        if key in self.balances:
            return False
        entity = self.balances[key] = _Entity(facts={"source_system_id": file.source_system_id})
        entity.link("account_id", number, amount, "account")
        entity.take("amount", amount, _decimal(amount))
        if as_of:
            entity.take("as_of_date", _Cell(as_of[0], as_of[1], as_of[2]))
        return True

    def add(self, file: SubmittedFileRows, cells: dict[str, _Cell]) -> str | None:
        """Take what one row says; return why part of it could not be used."""
        system = file.source_system_id
        key = {name: cell for name, cell in cells.items() if cell.value is not None}
        if file.layout == "crm_contacts":
            return self._contact(key, system)
        if file.layout == "custodian_positions":
            return self._position(file, key)
        number = key.get(
            {"crm_linked_accounts": "account_number", "book_of_business": "AcctNo"}.get(
                file.layout, "Acct #"
            )
        )
        if number is None:
            return NO_KEY
        account = self.account(number, system)
        if file.layout == "custodian_accounts":
            account.take("type", key.get("Acct Type"))
            account.take("registration_title", key.get("Account Title"))
            account.take("status", key.get("Status"))
            account.take("open_date", key.get("Open Date"), _date(key.get("Open Date")))
            reported = key.get("Value As Of")
            as_of = None
            if reported and (day := _date(reported)):
                as_of = (day, reported.record_id, reported.original)
            if not self.balance(file, number.value, key.get("Market Value"), as_of):
                return REPEATED
            return None
        if file.layout == "book_of_business":
            account.take("type", key.get("Type"))
            if not self.balance(file, number.value, key.get("Balance"), file.as_of):
                return REPEATED
            return None
        account.take("type", key.get("account_type"))
        contact = key.get("contact_id")
        if contact is None:
            return NO_KEY
        if contact.value not in self.clients:
            return UNKNOWN_CONTACT
        self.owners.setdefault((number.value, contact.value), contact)
        return None

    def _contact(self, cells: dict[str, _Cell], system: int) -> str | None:
        contact = cells.get("contact_id")
        if contact is None:
            return NO_KEY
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

    def _position(self, file: SubmittedFileRows, cells: dict[str, _Cell]) -> str | None:
        number, symbol = cells.get("Acct #"), cells.get("Symbol")
        if number is None or symbol is None:
            return NO_KEY
        self.account(number, file.source_system_id)
        security = self.securities.setdefault(symbol.value, _Entity())
        security.take("identifier", symbol)
        security.take("description", cells.get("Security Description"))
        security.take("asset_class", cells.get("Asset Class"))
        self.alias("security", symbol.value, file.source_system_id, symbol)
        key = (number.value, symbol.value, file.source_system_id)
        if key in self.holdings:
            return REPEATED
        holding = self.holdings[key] = _Entity(facts={"source_system_id": file.source_system_id})
        holding.link("account_id", number.value, number, "account")
        holding.link("security_id", symbol.value, symbol, "security")
        for column, fact in (("Quantity", "quantity"), ("Market Value", "value")):
            holding.take(fact, cells.get(column), _decimal(cells.get(column)))
        holding.take("as_of_date", cells.get("Price Date"), _date(cells.get("Price Date")))
        return None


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
            {
                "source_record_id": record,
                "fact": fact,
                "original_value": original,
                f"{target}_id": ids[target][key],
            }
            for key, entity in entities.items()
            for fact, record, original in entity.origins
        ]
    owners = []
    for (number, contact), cell in built.owners.items():
        account_id = ids["account"][number]
        client_id = ids["client"][contact]
        owners.append({"firm_id": firm_id, "account_id": account_id, "client_id": client_id})
        origins.append(
            {
                "source_record_id": cell.record_id,
                "fact": "owners",
                "original_value": cell.original,
                "account_id": account_id,
            }
        )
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


def build_model(connection: Connection, firm_id: int, files: list[SubmittedFileRows]) -> Model:
    """Replace the firm's model entities with what ``files`` say."""
    built = _Builder()
    records = t.source_record.c
    for file in sorted(files, key=lambda f: (LAYOUT_ORDER.index(f.layout), f.path)):
        query = select(records.id, records.standardized).where(
            records.firm_id == firm_id, records.submission_file_id == file.file_id
        )
        results = {record: values for record, values in connection.execute(query)}
        for row in data_rows(connection, firm_id, file.file_id):
            cells = {
                column: _Cell(result["value"], row.record_id, row.values[column])
                for column, result in results[row.record_id].items()
            }
            if reason := built.add(file, cells):
                built.unused.append(Unused(file.path, row.sheet, row.row_number, reason))
    for table in MODEL_TABLES:
        connection.execute(delete(table).where(table.c.firm_id == firm_id))
    return Model(_write(connection, firm_id, built), tuple(built.unused))
