"""Write the household summary as an Excel file that is the same whenever it is written (E36).

Text from a firm's files is always written as text, so no cell of it can act as a formula.
"""

from __future__ import annotations

import io
import re
import zipfile
from collections.abc import Sequence
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from onboardkit.ingest.files import SubmissionError
from onboardkit.workbook.content import Account, Household, Summary

OVERVIEW = "Overview"
AMOUNT = "#,##0.00"
WIDEST = 60
WARNING = PatternFill("solid", fgColor="FFF2CC")
# Written into the file in place of the time, so that it does not change the file.
FIXED = datetime(2000, 1, 1)
STAMP = re.compile(rb"(<dcterms:(created|modified)[^>]*>)[^<]*(</dcterms:\2>)")
SOURCES = {"custodian": "Custodian", "crm": "CRM", "book_of_business": "Book of business"}

ACCOUNT_HEADINGS = (
    "Account",
    "Type",
    "Owners",
    "Status",
    "Balance",
    "Balance from",
    "Balance date",
)


def _words(code: str) -> str:
    return code.replace("_", " ").capitalize().replace("ira", "IRA")


def _row(sheet: Worksheet, values: Sequence[object], bold: bool = False) -> None:
    number = sheet.max_row + 1 if sheet.cell(1, 1).value is not None else 1
    for column, value in enumerate(values, 1):
        cell = sheet.cell(number, column)
        if isinstance(value, str):
            cell.value = ILLEGAL_CHARACTERS_RE.sub("", value)
            cell.data_type = "s"  # never a formula, even when it starts with "="
        else:
            cell.value = value
        if isinstance(value, Decimal):
            cell.number_format = AMOUNT
        elif value is not None and not isinstance(value, str | int):
            cell.number_format = "yyyy-mm-dd"
        if bold:
            cell.font = Font(bold=True)


def _fit(sheet: Worksheet, skip: int) -> None:
    """Widths from the cells below the status lines, which run across the columns."""
    for number, column in enumerate(sheet.iter_cols(min_row=skip + 1), 1):
        longest = max(
            len(f"{c.value:,.2f}" if isinstance(c.value, Decimal) else str(c.value or ""))
            for c in column
        )
        sheet.column_dimensions[get_column_letter(number)].width = min(longest + 2, WIDEST)


def status_lines(summary: Summary) -> tuple[str, ...]:
    """What the top of every sheet says about how far the figures can be relied on."""
    if summary.pending:
        return (
            "DRAFT, NOT FINAL: review is not complete",
            f"Still waiting: {'; '.join(summary.pending)}",
        )
    return (f"Nothing waits for review (submission {summary.submission})",)


def _banner(sheet: Worksheet, summary: Summary) -> None:
    """The status, above everything, and in the header of each printed page."""
    for line in status_lines(summary):
        _row(sheet, (line,), bold=True)
        if summary.pending:
            sheet.cell(sheet.max_row, 1).fill = WARNING
    _row(sheet, (None,))
    header = sheet.oddHeader
    assert header is not None and header.center is not None
    header.center.text = "DRAFT - NOT FINAL" if summary.pending else ""


def sheet_names(names: Sequence[str]) -> list[str]:
    """Each name as Excel allows it: 31 characters, no ``[]:*?/\\``, and no two alike."""
    taken = {OVERVIEW.casefold(), "history"}  # Excel keeps "History" for itself
    found = []
    for name in names:
        clean = ILLEGAL_CHARACTERS_RE.sub("", re.sub(r"[\[\]:*?/\\]", " ", name))
        base = clean.strip().strip("'")[:31] or "Household"
        candidate, count = base, 1
        while candidate.casefold() in taken:
            count += 1
            suffix = f" ({count})"
            candidate = base[: 31 - len(suffix)] + suffix
        taken.add(candidate.casefold())
        found.append(candidate)
    return found


def _accounts(sheet: Worksheet, accounts: Sequence[Account]) -> None:
    _row(sheet, ACCOUNT_HEADINGS, bold=True)
    for a in accounts:
        _row(
            sheet,
            (
                a.number,
                _words(a.type),
                ", ".join(a.owners),
                _words(a.status),
                a.balance,
                SOURCES.get(a.source, ""),
                a.as_of,
            ),
        )


def _household(sheet: Worksheet, household: Household) -> None:
    _row(sheet, (household.name,), bold=True)
    if household.advisor:
        _row(sheet, ("Advisor", household.advisor))
    if household.members:
        _row(sheet, ())
        _row(sheet, ("Member", "Role"), bold=True)
        for member in household.members:
            _row(sheet, (member.name, _words(member.role)))
    _row(sheet, (None,))
    _accounts(sheet, household.accounts)
    _row(sheet, ("Total", None, None, None, household.total), bold=True)
    if household.without_balance:
        _row(sheet, (f"No balance for: {', '.join(household.without_balance)}",))
    if household.concerns:
        _row(sheet, (None,))
        _row(sheet, ("Open high-severity exceptions",), bold=True)
        _row(sheet, ("Account", "What disagrees"), bold=True)
        for concern in household.concerns:
            _row(sheet, (concern.account, concern.said))
    if household.closed:
        _row(sheet, (None,))
        _row(sheet, ("Closed accounts, not in the total",), bold=True)
        _accounts(sheet, household.closed)


def _overview(sheet: Worksheet, summary: Summary, names: Sequence[str]) -> None:
    _banner(sheet, summary)
    _row(sheet, (summary.firm,), bold=True)
    _row(sheet, (None,))
    headings = (
        "Household",
        "Sheet",
        "Advisor",
        "Open accounts",
        "Without a balance",
        "Total",
        "High-severity exceptions",
    )
    _row(sheet, headings, bold=True)
    homes = [*summary.households]
    if summary.unassigned.accounts or summary.unassigned.closed:
        homes.append(summary.unassigned)
    for home, name in zip(homes, names, strict=True):
        _row(
            sheet,
            (
                home.name,
                name,
                home.advisor,
                len(home.accounts),
                len(home.without_balance),
                home.total,
                len(home.concerns),
            ),
        )
    _row(
        sheet,
        (
            "Firm total",
            None,
            None,
            sum(len(h.accounts) for h in homes),
            sum(len(h.without_balance) for h in homes),
            summary.total,
            sum(len(h.concerns) for h in homes),
        ),
        bold=True,
    )


def _without_time(data: bytes) -> bytes:
    """The same file with the time taken out of its properties and of each part's header."""
    fixed = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as source, zipfile.ZipFile(fixed, "w") as target:
        for name in source.namelist():
            content = source.read(name)
            if name == "docProps/core.xml":
                content = STAMP.sub(rb"\g<1>2000-01-01T00:00:00Z\g<3>", content)
            part = zipfile.ZipInfo(name, FIXED.timetuple()[:6])
            part.compress_type = zipfile.ZIP_DEFLATED
            target.writestr(part, content)
    return fixed.getvalue()


def render(summary: Summary) -> bytes:
    homes = [*summary.households]
    if summary.unassigned.accounts or summary.unassigned.closed:
        homes.append(summary.unassigned)
    names = sheet_names([h.name for h in homes])
    book = Workbook()
    first = book.active
    assert first is not None
    first.title = OVERVIEW
    _overview(first, summary, names)
    skip = len(status_lines(summary))
    _fit(first, skip)
    for home, name in zip(homes, names, strict=True):
        sheet = book.create_sheet(name)
        _banner(sheet, summary)
        _household(sheet, home)
        _fit(sheet, skip)
    book.properties.created = FIXED
    buffer = io.BytesIO()
    book.save(buffer)
    return _without_time(buffer.getvalue())


def write(summary: Summary, out: Path) -> None:
    if out.suffix.lower() != ".xlsx":
        raise SubmissionError(f"the workbook is an .xlsx file, not {out.name!r}")
    try:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(render(summary))
    except OSError as error:
        raise SubmissionError(f"could not write {out.name}: {error.strerror}") from None
