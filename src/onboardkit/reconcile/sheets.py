"""What the files state that the model does not hold: status in a note, owners named, and the
accounts on a book of business's archive sheet (E35).

A book has no status or registration column; a hand-kept one writes them in its notes.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import NamedTuple

from sqlalchemy import Connection, select

from onboardkit.ingest.records import data_rows
from onboardkit.model import tables as t
from onboardkit.standardize.amounts import parse_money
from onboardkit.standardize.categories import category
from onboardkit.standardize.identifiers import account_number, account_shape

ARCHIVE = "archive"
CLOSED, OPEN = "closed", "open"
BOOK = "book_of_business"
SOLE_OWNER = re.compile(r"sole owner:\s*(.+)", re.IGNORECASE)


@dataclass(frozen=True)
class Stated:
    """What one source says about one fact, and where it says it."""

    value: str
    written: str  # the text of the cell
    where: str  # file, sheet and row


class Person(NamedTuple):
    first: str
    last: str


class Contact(NamedTuple):
    first: str
    last: str
    street: str
    household: str  # the CRM's id for it
    household_name: str
    where: str


@dataclass
class Sheets:
    """By account number."""

    status: dict[str, dict[str, Stated]] = field(default_factory=dict)  # then by source
    owners: dict[str, tuple[list[str], str]] = field(default_factory=dict)  # custodian's
    linked: dict[str, dict[str, str]] = field(default_factory=dict)  # CRM contact to where
    sole_owner: dict[str, Stated] = field(default_factory=dict)  # the book's note
    archived: dict[str, dict[str, Stated]] = field(default_factory=dict)  # fact to what it says
    listed: dict[str, str] = field(default_factory=dict)  # every account the book lists
    has_archive: bool = False
    named: dict[str, tuple[list[Person], str]] = field(default_factory=dict)  # custodian's owners
    streets: dict[str, str] = field(default_factory=dict)  # the custodian's mailing address
    contacts: dict[str, Contact] = field(default_factory=dict)  # by the CRM's contact id


def _where(path: str, sheet: str | None, row: int) -> str:
    return f"{path}{f' [{sheet}]' if sheet else ''} row {row}"


def book_status(note: str, archived: bool) -> str:
    """What a book says of an account: its note, or else the sheet it is on."""
    start = note.strip().lower()
    if start.startswith(CLOSED):
        return CLOSED
    if start.startswith("active"):
        return OPEN
    return CLOSED if archived else OPEN


def _archive_rows(
    connection: Connection, firm_id: int, file_id: int
) -> Iterator[tuple[str, int, dict[str, str]]]:
    """(sheet, row number, header to text) of each archive row, which intake left unused."""
    r = t.source_record.c
    query = (
        select(r.sheet, r.row_number, r.raw_text)
        .where(r.firm_id == firm_id, r.submission_file_id == file_id)
        .order_by(r.id)
    )
    headers: dict[str, list[str]] = {}
    for sheet, number, text in connection.execute(query):
        if sheet is None or sheet.strip().lower() != ARCHIVE:
            continue
        cells = [str(cell).strip() for cell in json.loads(text)]
        if "AcctNo" in cells:
            headers[sheet] = cells
        elif sheet in headers:
            yield sheet, number, dict(zip(headers[sheet], cells, strict=False))


def read(connection: Connection, firm_id: int, submission_id: int) -> Sheets:
    f = t.submission_file.c
    files = connection.execute(
        select(f.id, f.path, f.layout)
        .where(f.firm_id == firm_id, f.submission_id == submission_id, f.layout.is_not(None))
        .order_by(f.path)
    ).all()
    r = t.source_record.c
    clean = {
        row.id: row.standardized
        for row in connection.execute(
            select(r.id, r.standardized).where(r.firm_id == firm_id, r.standardized.is_not(None))
        )
    }
    found = Sheets()
    custodian_numbers = []
    for file in files:
        if file.layout not in ("custodian_accounts", "crm_contacts", "crm_linked_accounts", BOOK):
            continue
        for row in data_rows(connection, firm_id, file.id):
            values = clean.get(row.record_id) or {}
            where = _where(file.path, row.sheet, row.row_number)
            if file.layout == "custodian_accounts":
                number = values.get("Acct #", {}).get("value")
                if not number:
                    continue
                custodian_numbers.append(number)
                if status := values.get("Status", {}).get("value"):
                    said = Stated(status, row.values["Status"], where)
                    found.status.setdefault(number, {})["custodian"] = said
                named = [row.values.get(c, "").strip() for c in ("Owner 1", "Owner 2")]
                found.owners[number] = ([name for name in named if name], where)
                people = [
                    Person(name["first"], name["last"])
                    for c in ("Owner 1", "Owner 2")
                    if (name := values.get(c, {}).get("value"))
                ]
                found.named[number] = (people, where)
                found.streets[number] = row.values.get("Mail Addr", "")
            elif file.layout == "crm_contacts":
                told = {c: values.get(c, {}).get("value") or "" for c in values}
                if (key := told.get("contact_id")) and told.get("last_name"):
                    found.contacts.setdefault(
                        key,
                        Contact(
                            told.get("first_name", ""),
                            told["last_name"],
                            row.values.get("street", ""),
                            told.get("household_id", ""),
                            told.get("household_name", ""),
                            where,
                        ),
                    )
            elif file.layout == "crm_linked_accounts":
                number = values.get("account_number", {}).get("value")
                contact = values.get("contact_id", {}).get("value")
                if number and contact:
                    found.linked.setdefault(number, {})[contact] = where
            else:
                number = values.get("AcctNo", {}).get("value")
                if not number:
                    continue
                note = row.values.get("Notes", "")
                found.listed.setdefault(number, where)
                status = book_status(note, archived=False)
                found.status.setdefault(number, {})[BOOK] = Stated(status, note, where)
                if sole := SOLE_OWNER.match(note.strip()):
                    found.sole_owner[number] = Stated(sole[1].strip(), note, where)
    shape = account_shape(custodian_numbers)
    for file in files:
        if file.layout != BOOK:
            continue
        for sheet, number_of_row, cells in _archive_rows(connection, firm_id, file.id):
            found.has_archive = True
            number = account_number(cells.get("AcctNo", ""), shape).value
            if not number:
                continue
            where = _where(file.path, sheet, number_of_row)
            found.listed.setdefault(number, where)
            note = cells.get("Notes", "")
            by_source = found.status.setdefault(number, {})
            by_source.setdefault(BOOK, Stated(book_status(note, archived=True), note, where))
            facts = found.archived.setdefault(number, {})
            written = cells.get("Balance", "")
            if (amount := parse_money(written).value) is not None:
                facts["balance"] = Stated(f"{amount:.2f}", written, where)
            written = cells.get("Type", "")
            if kind := category("account_type", written).value:
                facts["type"] = Stated(kind, written, where)
    return found
