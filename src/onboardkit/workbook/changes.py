"""What changed between the files as sent and the result (E39-S1).

Four sheets: where each balance in the summary is written, which values were cleaned, which
rows make up one record, and what was decided.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any

from openpyxl import Workbook
from sqlalchemy import Connection, Engine, select

from onboardkit.ingest.records import data_rows
from onboardkit.ingest.submit import find_firm
from onboardkit.model import log
from onboardkit.model import tables as t
from onboardkit.standardize.apply import column_map
from onboardkit.workbook.content import Summary, summarize
from onboardkit.workbook.write import SOURCES, banner, fit, row, save, status_lines, write_file

FIGURES = (
    "Household",
    "Account",
    "Balance",
    "In total",
    "As written",
    "Source",
    "File",
    "Sheet",
    "Row",
    "Column",
)
CLEANED = ("File", "Sheet", "Row", "Column", "As sent", "Used as", "Why")
COMBINED = ("Record", "Name", "Source", "File", "Sheet", "Row", "Why one record")
DECIDED = ("When", "Who", "What", "About", "Was", "Why")

# What was done to a value, by the converter of its column.
REASONS = {
    "text": "spaces around the text removed",
    "date": "read as a date",
    "money": "read as an amount of money",
    "quantity": "read as a number",
    "account_number": "written as an account number",
    "key": "written as a key",
    "name": "name tidied",
    "suffix": "name suffix tidied",
    "owner": "split into the parts of a name",
    "phone": "phone number written one way",
    "state": "state written one way",
    "postal_code": "postal code written one way",
    "address": "address written one way",
    "account_type": "read as one of the account types",
    "account_status": "read as one of the account statuses",
    "household_role": "read as one of the household roles",
    "asset_class": "read as one of the asset classes",
}


@dataclass(frozen=True)
class Changes:
    summary: Summary
    figures: tuple[tuple[object, ...], ...]
    cleaned: tuple[tuple[object, ...], ...]
    combined: tuple[tuple[object, ...], ...]
    decided: tuple[tuple[object, ...], ...]


def _used(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, dict):  # a name or an address, in its parts
        return "; ".join(f"{k.replace('_', ' ')}: {v}" for k, v in value.items() if v)
    return str(value).replace("_", " ")


def _why(converter: str, value: Any, flags: list[str]) -> str:
    said = "could not be read; left empty" if value is None else REASONS[converter]
    noted = ", ".join(f.replace("_", " ") for f in flags if f != "unreadable")
    return f"{said} ({noted})" if noted else said


def _cleaned(connection: Connection, firm_id: int) -> list[tuple[object, ...]]:
    """Every value the clean model says differently from the file, once per cell."""
    s, f, r = t.submission.c, t.submission_file.c, t.source_record.c
    held = connection.execute(select(s.id).where(s.firm_id == firm_id, s.in_model)).scalar_one()
    files = connection.execute(
        select(f.id, f.path, f.layout)
        .where(f.firm_id == firm_id, f.submission_id == held, f.outcome == "loaded")
        .order_by(f.path)
    ).all()
    columns = column_map()
    found: dict[tuple[str, str, int, str], tuple[object, ...]] = {}
    for file in files:
        if file.layout not in columns:
            continue
        results = dict(
            connection.execute(
                select(r.id, r.standardized).where(
                    r.firm_id == firm_id, r.submission_file_id == file.id
                )
            ).all()
        )
        for data in data_rows(connection, firm_id, file.id):
            for column, converter in columns[file.layout].items():
                result = (results[data.record_id] or {}).get(column)
                if not result or not (result["changed"] or result["flags"]):
                    continue
                at = data.filled.get(column, data.row_number)
                found[file.path, data.sheet or "", at, column] = (
                    file.path,
                    data.sheet or "",
                    at,
                    column,
                    data.values[column],
                    _used(result["value"]),
                    _why(converter, result["value"], result["flags"]),
                )
    return [found[key] for key in sorted(found)]


def _figures(connection: Connection, firm_id: int, summary: Summary) -> list[tuple[object, ...]]:
    """Each account of the summary, with the cell its balance was read from."""
    o, b, a = t.value_origin.c, t.balance.c, t.account.c
    r, s = t.source_record.c, t.source_system.c
    query = (
        select(
            a.account_number,
            s.kind,
            b.amount,
            o.original_value,
            r.file,
            r.sheet,
            r.row_number,
            o.column_name,
        )
        .select_from(
            t.value_origin.join(t.balance, b.id == o.balance_id)
            .join(t.account, a.id == b.account_id)
            .join(t.source_record, r.id == o.source_record_id)
            .join(t.source_system, s.id == b.source_system_id)
        )
        .where(o.firm_id == firm_id, o.fact == "amount", o.chosen)
        .order_by(r.file, r.sheet, r.row_number)
    )
    cells: dict[tuple[str, str, Decimal], Any] = {}
    for found in connection.execute(query):
        cells.setdefault((found.account_number or "", found.kind, found.amount), found)
    rows: list[tuple[object, ...]] = []
    for household in (*summary.households, summary.unassigned):
        listed = [(account, "yes") for account in household.accounts]
        listed += [(account, "no: closed") for account in household.closed]
        for account, counted in listed:
            start = (household.name, account.number, account.balance, counted)
            if account.balance is None:
                rows.append((*start, "no source states one"))
                continue
            cell = cells[account.number, account.source, account.balance]
            rows.append(
                (
                    *start,
                    cell.original_value,
                    SOURCES[account.source],
                    cell.file,
                    cell.sheet or "",
                    cell.row_number,
                    cell.column_name,
                )
            )
    return rows


APPROVED = "approved as the same person by a reviewer"
AUTOMATIC = "matched above the firm's threshold"

_Pair = tuple[tuple[int, str], tuple[int, str], str]  # two (record, slot), and who said so


def _pairs(connection: Connection, firm_id: int) -> list[_Pair]:
    """The mentions a person or a threshold said are the same person."""
    found: list[_Pair] = []
    d = t.match_decision.c
    for table, wanted, said in (
        (t.match_decision, (d.kind == "person", d.decision == "approved"), APPROVED),
        (t.threshold_merge, (), AUTOMATIC),
    ):
        c = table.c
        query = (
            select(c.left_record_id, c.left_slot, c.right_record_id, c.right_slot)
            .where(c.firm_id == firm_id, *wanted)
            .order_by(c.left_record_id, c.left_slot, c.right_record_id, c.right_slot)
        )
        found += [((a, b), (x, y), said) for a, b, x, y in connection.execute(query)]
    return found


def _joined(
    rows: set[int], owned: set[int], accounts: dict[int, set[int]], pairs: list[_Pair]
) -> dict[int, str]:
    """Why each row of a person belongs to them, for the rows a match explains.

    ``rows`` are those the person's own facts come from. A row naming an owner is added only
    when the model did make this person an owner of its account.
    """
    why: dict[int, str] = {}
    reached = set(rows)
    while True:
        grown = False
        for left, right, said in pairs:
            for (mine, _), (other, slot) in ((left, right), (right, left)):
                if mine not in reached or other == mine:
                    continue
                if other in rows:
                    if mine in rows:  # two contacts that were combined
                        why[other] = said
                elif slot.startswith("owner ") and accounts.get(other, set()) & owned:
                    why.setdefault(other, said)
                    if other not in reached:
                        reached.add(other)
                        grown = True
        if not grown:
            return why


def _combined(connection: Connection, firm_id: int) -> list[tuple[object, ...]]:
    """Accounts and people built from more than one row, and why those rows belong together."""
    o, r, s = t.value_origin.c, t.source_record.c, t.source_system.c
    accounts = {
        row.id: row.account_number or ""
        for row in connection.execute(select(t.account).where(t.account.c.firm_id == firm_id))
    }
    people = {
        row.id: " ".join(p for p in (row.first_name, row.last_name, row.suffix) if p)
        for row in connection.execute(select(t.client).where(t.client.c.firm_id == firm_id))
    }
    owned: dict[int, set[int]] = defaultdict(set)
    a = t.account_owner.c
    for account_id, client_id in connection.execute(
        select(a.account_id, a.client_id).where(a.firm_id == firm_id)
    ):
        owned[client_id].add(account_id)
    # A balance or a holding is part of its account.
    of: dict[str, dict[int, int]] = {
        name: dict(
            connection.execute(
                select(table.c.id, table.c.account_id).where(table.c.firm_id == firm_id)
            ).all()
        )
        for name, table in (("balance", t.balance), ("holding", t.holding))
    }
    query = (
        select(
            o.client_id,
            o.account_id,
            o.balance_id,
            o.holding_id,
            r.id,
            r.file,
            r.sheet,
            r.row_number,
            s.kind,
        )
        .select_from(
            t.value_origin.join(t.source_record, r.id == o.source_record_id).join(
                t.source_system, s.id == r.source_system_id
            )
        )
        .where(o.firm_id == firm_id)
    )
    place: dict[int, tuple[str, str, str, int]] = {}  # each record: source, file, sheet, row
    of_account: dict[int, set[int]] = defaultdict(set)  # account to its records
    of_person: dict[int, set[int]] = defaultdict(set)
    in_accounts: dict[int, set[int]] = defaultdict(set)  # record to its accounts
    for found in connection.execute(query):
        place[found.id] = (found.kind, found.file, found.sheet or "", found.row_number)
        account = found.account_id or of["balance"].get(found.balance_id)
        account = account or of["holding"].get(found.holding_id)
        if found.client_id:
            of_person[found.client_id].add(found.id)
        elif account:
            of_account[account].add(found.id)
            in_accounts[found.id].add(account)
    pairs = _pairs(connection, firm_id)
    rows: list[tuple[str, str, int, str, str, str, int, str]] = []

    def add(what: str, name: str, why: dict[int, str]) -> None:
        if len(why) < 2:
            return
        for record, said in why.items():
            source, file, sheet, number = place[record]
            rows.append((what, name, record, SOURCES[source], file, sheet, number, said))

    for entity, records in of_account.items():
        add("Account", accounts[entity], dict.fromkeys(records, "same account number"))
    for entity, records in of_person.items():
        joined = _joined(records, owned[entity], in_accounts, pairs)
        add("Person", people[entity], dict.fromkeys(records, "the CRM contact") | joined)
    rows.sort(key=lambda x: (x[0], x[1], x[4], x[5], x[6]))
    return [(what, name, source, *rest) for what, name, _, source, *rest in rows]


def changes(engine: Engine, firm: str) -> Changes:
    summary = summarize(engine, firm)  # refuses a firm with no model
    decided = tuple(
        (
            f"{e.at:%Y-%m-%d %H:%M}",
            e.who,
            e.action,
            e.subject,
            e.was or "",
            e.why or "",
        )
        for e in log.history(engine, firm)
    )
    with engine.connect() as connection:
        firm_id = find_firm(connection, firm)
        return Changes(
            summary,
            tuple(_figures(connection, firm_id, summary)),
            tuple(_cleaned(connection, firm_id)),
            tuple(_combined(connection, firm_id)),
            decided,
        )


def render(made: Changes) -> bytes:
    book = Workbook()
    first = book.active
    assert first is not None
    book.remove(first)
    for title, headings, rows in (
        ("Figures", FIGURES, made.figures),
        ("Cleaned values", CLEANED, made.cleaned),
        ("Combined records", COMBINED, made.combined),
        ("Decisions", DECIDED, made.decided),
    ):
        sheet = book.create_sheet(title)
        banner(sheet, made.summary)
        row(sheet, headings, bold=True)
        for values in rows:
            row(sheet, values)
        fit(sheet, len(status_lines(made.summary)))
    return save(book)


def write(made: Changes, out: Path) -> None:
    write_file(out, render(made))
