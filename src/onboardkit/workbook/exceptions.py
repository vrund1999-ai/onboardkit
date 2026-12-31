"""The internal view: every exception, with what was done about it (E38-S1).

It is a file of its own, so that sending the household summary never sends this.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from openpyxl import Workbook
from openpyxl.worksheet.worksheet import Worksheet
from sqlalchemy import Engine

from onboardkit.reconcile.work import Item, worklist
from onboardkit.workbook.content import Summary, described, summarize
from onboardkit.workbook.write import banner, fit, row, save, status_lines, write_file

INTERNAL = "INTERNAL - NOT FOR CLIENTS"
HEADINGS = (
    "Severity",
    "Exception",
    "Household",
    "What disagrees",
    "Believed value",
    "Other value",
    "Where it is written",
    "Status",
    "Assigned to",
    "Note",
)


@dataclass(frozen=True)
class View:
    summary: Summary
    items: tuple[Item, ...]  # as the list to work orders them


def view(engine: Engine, firm: str) -> View:
    return View(summarize(engine, firm), tuple(worklist(engine, firm)))


def _households(summary: Summary) -> dict[str, str]:
    return {
        account.number: household.name
        for household in (*summary.households, summary.unassigned)
        for account in (*household.accounts, *household.closed)
    }


def _sheet(sheet: Worksheet, summary: Summary, items: list[Item]) -> None:
    banner(sheet, summary, first=INTERNAL)
    households = _households(summary)
    row(sheet, HEADINGS, bold=True)
    for item in items:
        finding = item.finding
        status = "open again" if item.reopened else item.status
        row(
            sheet,
            (
                item.severity,
                item.key,
                households.get(finding.account_number, ""),
                described(finding),
                finding.believed_value,
                finding.value,
                finding.where,
                status,
                item.assignee or "",
                item.note or "",
            ),
        )


def render(made: View) -> bytes:
    book = Workbook()
    first = book.active
    assert first is not None
    first.title = "Open"
    still = [i for i in made.items if i.status == "open"]
    closed = [i for i in made.items if i.status != "open"]
    skip = 1 + len(status_lines(made.summary))  # the internal line and the status
    for sheet, items in ((first, still), (book.create_sheet("Closed"), closed)):
        _sheet(sheet, made.summary, items)
        fit(sheet, skip)
    return save(book)


def write(made: View, out: Path) -> None:
    write_file(out, render(made))
