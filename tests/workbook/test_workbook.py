"""The household summary workbook (E36)."""

from __future__ import annotations

import io
import time
from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path

import openpyxl
import pytest
from sqlalchemy import Engine

from onboardkit.datagen.pipeline import DatasetResult
from onboardkit.ingest.files import SubmissionError
from onboardkit.ingest.submit import submit
from onboardkit.reconcile.rules import change
from onboardkit.standardize.apply import standardize
from onboardkit.workbook.content import Account, Household, Member, Summary, summarize
from onboardkit.workbook.write import render, sheet_names, write
from tests.review.test_queue import engine

__all__ = ["engine"]


def account(number: str, balance: str | None, status: str = "open") -> Account:
    amount = None if balance is None else Decimal(balance)
    return Account(number, "roth_ira", status, ("=1+1",), amount, "custodian", None)


def read(data: bytes) -> Iterator[list[object]]:
    for sheet in openpyxl.load_workbook(io.BytesIO(data)):
        for row in sheet.iter_rows():
            yield [cell.value for cell in row]


def summary() -> Summary:
    home = Household(
        "=Ray: [Home]",
        "Sam",
        (Member("Jo Ray", "primary"),),
        (account("A1", "10.50"), account("A2", None)),
        (account("A3", "99.00", "closed"),),
    )
    return Summary("Firm", (home,), Household("No household", "", (), (), ()))


def test_totals_leave_out_closed_accounts_and_name_those_without_a_balance() -> None:
    made = summary()
    assert made.total == Decimal("10.50")
    assert made.households[0].without_balance == ("A2",)


def test_text_is_never_a_formula_and_a_sheet_name_is_one_excel_allows() -> None:
    book = openpyxl.load_workbook(io.BytesIO(render(summary())))
    assert book.sheetnames == ["Overview", "=Ray   Home"]
    cells = [cell for sheet in book for row in sheet.iter_rows() for cell in row]
    assert not [cell for cell in cells if cell.data_type == "f"]
    assert any(cell.value == "=1+1" for cell in cells)


def test_sheet_names_stay_short_and_apart() -> None:
    long = "A" * 40
    first, second, third = sheet_names([long, long, "overview"])
    assert (first, second, third) == ("A" * 31, "A" * 27 + " (2)", "overview (2)")


def test_the_same_content_gives_the_same_bytes_at_another_time() -> None:
    first = render(summary())
    time.sleep(2.1)  # past the two-second step of a zip file's clock
    assert render(summary()) == first


def test_only_an_xlsx_file_is_written(tmp_path: Path) -> None:
    with pytest.raises(SubmissionError):
        write(summary(), tmp_path / "report.csv")


@pytest.mark.db
def test_the_sample_firm_has_every_household_and_totals_that_add_up(
    engine: Engine, sample_dataset: DatasetResult
) -> None:
    submission, _ = submit(engine, sample_dataset.path / "exports", "Firm")
    standardize(engine, "Firm", submission.id)
    made = summarize(engine, "Firm")
    homes = (*made.households, made.unassigned)
    open_accounts = [a for h in homes for a in h.accounts]
    assert made.households
    assert made.total == sum(h.total for h in homes)
    assert made.total == sum(a.balance for a in open_accounts if a.balance is not None)
    assert {a.source for a in open_accounts if a.balance is not None} <= {
        "custodian",
        "crm",
        "book_of_business",
    }
    first = render(made)
    assert len(openpyxl.load_workbook(io.BytesIO(first)).sheetnames) == 1 + len(made.households) + (
        1 if made.unassigned.accounts or made.unassigned.closed else 0
    )
    assert any("Firm total" in row for row in read(first))

    standardize(engine, "Firm", submission.id)  # a rebuild gives new ids and the same file
    assert render(summarize(engine, "Firm")) == first

    change(engine, "Firm", "book_of_business,custodian,crm")
    again = summarize(engine, "Firm")
    assert "book_of_business" in {a.source for h in again.households for a in h.accounts}
    assert render(again) != first
