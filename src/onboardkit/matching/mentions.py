"""What each row says about a person or household (E20-S1).

The model holds only what exact keys connect, so matching starts from the standardized rows: a
CRM contact, each owner of a custodian account, and the household written in the book of
business, with the people it names. Nothing is stored and nothing is compared here.

A mention is identified by the source record of its row and its slot, which stay the same when
the model is rebuilt. Every fact cites the cell it was read from.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import Any, Literal

from sqlalchemy import Connection, select

from onboardkit.ingest.records import DataRow, data_rows
from onboardkit.ingest.submit import firm_and_submission
from onboardkit.matching.households import split_household
from onboardkit.model import tables as t
from onboardkit.standardize.names import ORDER_ASSUMED, clean_name

NO_NAME = "no_name"
UNKNOWN_CONTACT = "unknown_contact"
UNREADABLE_NAME = "unreadable_name"


@dataclass(frozen=True)
class Fact:
    value: str
    record_id: int  # the source record of the row the text is written on
    column: str
    shared: bool = False  # the row states it for its owners without saying which one


@dataclass(frozen=True)
class Mention:
    kind: Literal["person", "household"]
    record_id: int
    slot: str  # "contact", "owner 1", "household", "adult 1"
    source: str
    file: str
    sheet: str | None
    row_number: int
    facts: dict[str, Fact]
    # The accounts of the row or, for a CRM contact, of the rows that link accounts to it.
    accounts: tuple[Fact, ...] = ()
    flags: tuple[str, ...] = ()
    linked: tuple[int, ...] = ()  # other rows that speak of the same contact


@dataclass
class _Row:
    """One data row with its standardized values."""

    file: str
    source: str
    row: DataRow
    results: dict[str, Any]
    records: dict[int, int]  # row number to source record, for filled-down values

    def record_of(self, column: str) -> int:
        above = self.row.filled.get(column)
        return self.records[above] if above is not None else self.row.record_id

    def fact(self, column: str, shared: bool = False, part: str | None = None) -> Fact | None:
        result = self.results.get(column)
        value = result["value"] if result else None
        if part is not None and value is not None:
            value = value[part]
        return Fact(value, self.record_of(column), column, shared) if value else None

    def text(self, column: str) -> Fact | None:
        """The cell as written, for what standardizing could not read."""
        value = self.row.values.get(column, "").strip()
        return Fact(value, self.record_of(column), column) if value else None

    def mention(
        self,
        kind: Literal["person", "household"],
        slot: str,
        facts: dict[str, Fact | None],
        accounts: tuple[Fact | None, ...] = (),
        flags: tuple[str, ...] = (),
    ) -> Mention:
        return Mention(
            kind,
            self.row.record_id,
            slot,
            self.source,
            self.file,
            self.row.sheet,
            self.row.row_number,
            {name: fact for name, fact in facts.items() if fact},
            tuple(account for account in accounts if account),
            flags,
        )


CONTACT_FACTS = {
    "first_name": "first_name",
    "last_name": "last_name",
    "suffix": "suffix",
    "date_of_birth": "date_of_birth",
    "email": "email",
    "phone": "phone",
    "street": "street",
    "city": "city",
    "state": "state",
    "postal_code": "zip",
    "contact_key": "contact_id",
    "household_key": "household_id",
    "role": "household_role",
}


def _contact(row: _Row, accounts: tuple[Fact, ...], linked: tuple[int, ...]) -> list[Mention]:
    facts = {name: row.fact(column) for name, column in CONTACT_FACTS.items()}
    flags = () if facts["first_name"] or facts["last_name"] else (NO_NAME,)
    person = row.mention("person", "contact", facts, accounts, flags)
    found = [Mention(**{**person.__dict__, "linked": linked})]
    if facts["household_key"]:
        household = {
            "household_key": facts["household_key"],
            "name": row.fact("household_name"),
            "advisor": row.fact("advisor"),
        }
        found.append(row.mention("household", "household", household, accounts))
    return found


def _owners(row: _Row) -> list[Mention]:
    """One person for each owner. The address and tax id belong to one owner only if alone."""
    written = [c for c in ("Owner 1", "Owner 2") if row.row.values.get(c, "").strip()]
    shared = len(written) > 1
    street = row.fact("Mail Addr", shared, "street")
    details = {
        "street": street,
        "city": row.fact("Mail Addr", shared, "city"),
        "state": row.fact("Mail Addr", shared, "state"),
        "postal_code": row.fact("Mail Addr", shared, "postal_code"),
        # An address standardizing could not split is kept whole.
        "address_text": None if street else row.text("Mail Addr"),
        "tax_id_last4": row.fact("TIN Last4", shared),
    }
    found = []
    # A row that names nobody still has an owner, so it is kept and marked.
    for column in written or ["Owner 1"]:
        parts = {
            "first_name": row.fact(column, part="first"),
            "middle_name": row.fact(column, part="middle"),
            "last_name": row.fact(column, part="last"),
            "suffix": row.fact(column, part="suffix"),
        }
        flags: tuple[str, ...] = tuple(row.results.get(column, {}).get("flags", ()))
        if not parts["last_name"]:
            flags = (UNREADABLE_NAME,) if row.text(column) else (NO_NAME,)
            parts["name_text"] = row.text(column)
        slot = f"owner {column[-1]}"
        account = (row.fact("Acct #"),)
        found.append(row.mention("person", slot, {**parts, **details}, account, flags))
    return found


def _book(row: _Row) -> list[Mention]:
    """The household as written, and each adult it names.

    An adult is tied to the row's account because the household is written on it, which does not
    say that the adult owns it.
    """
    name = row.fact("Household")
    account = (row.fact("AcctNo"),)
    advisor = row.fact("Advisor")
    if name is None:
        return [row.mention("household", "household", {"advisor": advisor}, account, (NO_NAME,))]
    split = split_household(name.value)
    facts = {"name": name, "advisor": advisor}
    found = [row.mention("household", "household", facts, account, split.flags)]
    for number, adult in enumerate(split.adults, start=1):
        parts: dict[str, Fact | None] = {}
        for key, word in zip(
            ("first_name", "middle_name", "last_name", "suffix"), adult, strict=True
        ):
            # Cased like any other name; the household text may be shouted.
            value = word if key == "suffix" or word is None else clean_name(word).value
            parts[key] = Fact(value, name.record_id, name.column) if value else None
        flags = (ORDER_ASSUMED,) if ORDER_ASSUMED in split.flags else ()
        found.append(row.mention("person", f"adult {number}", parts, account, flags))
    return found


def _rows(connection: Connection, firm_id: int, submission_id: int) -> list[tuple[str, _Row]]:
    """(layout, row) for every data row of the submission's recognized files."""
    files = t.submission_file.c
    found = connection.execute(
        select(files.id, files.path, files.layout, t.source_system.c.kind)
        .join(t.source_system, t.source_system.c.id == files.source_system_id)
        .where(
            files.firm_id == firm_id,
            files.submission_id == submission_id,
            files.outcome == "loaded",
            files.layout.is_not(None),
        )
        .order_by(files.path)
    ).all()
    records = t.source_record.c
    rows = []
    for file in found:
        values: dict[int, Any] = {}
        numbers: dict[str | None, dict[int, int]] = defaultdict(dict)
        for record_id, sheet, number, standardized in connection.execute(
            select(records.id, records.sheet, records.row_number, records.standardized).where(
                records.firm_id == firm_id, records.submission_file_id == file.id
            )
        ):
            values[record_id] = standardized
            numbers[sheet][number] = record_id
        for row in data_rows(connection, firm_id, file.id):
            results = values[row.record_id] or {}
            built = _Row(file.path, file.kind, row, results, numbers[row.sheet])
            rows.append((file.layout, built))
    return rows


def reference(mention: Mention) -> str:
    """How a person names a mention: ``file:row:slot``, with ``[sheet]`` after the file."""
    sheet = f"[{mention.sheet}]" if mention.sheet else ""
    return f"{mention.file}{sheet}:{mention.row_number}:{mention.slot}"


def mentions(connection: Connection, firm: str, submission_id: int) -> list[Mention]:
    """Every person and household mentioned by a standardized submission, in file order."""
    firm_id = firm_and_submission(connection, firm, submission_id)
    rows = _rows(connection, firm_id, submission_id)
    accounts: dict[str, list[Fact]] = defaultdict(list)
    linked: dict[str, list[int]] = defaultdict(list)
    for layout, row in rows:
        if layout == "crm_linked_accounts" and (contact := row.fact("contact_id")):
            linked[contact.value].append(row.row.record_id)
            if account := row.fact("account_number"):
                accounts[contact.value].append(account)
    known = {
        key.value
        for layout, row in rows
        if layout == "crm_contacts" and (key := row.fact("contact_id"))
    }
    found: list[Mention] = []
    for layout, row in rows:
        if layout == "crm_contacts":
            key = row.fact("contact_id")
            found += _contact(
                row,
                tuple(accounts.get(key.value, ())) if key else (),
                tuple(linked.get(key.value, ())) if key else (),
            )
        elif layout == "crm_linked_accounts":
            contact = row.fact("contact_id")
            if contact is None or contact.value not in known:
                # The link is all there is of this person: kept, with no name.
                facts = {"contact_key": contact}
                linked_to = (row.fact("account_number"),)
                flags = (NO_NAME, UNKNOWN_CONTACT)
                found.append(row.mention("person", "contact", facts, linked_to, flags))
        elif layout == "custodian_accounts":
            found += _owners(row)
        elif layout == "book_of_business":
            found += _book(row)
    return found
