"""How the result differs from the files as sent (E39)."""

from __future__ import annotations

import csv
import io

import openpyxl
import pytest
from sqlalchemy import Engine

from onboardkit.datagen.pipeline import DatasetResult
from onboardkit.ingest.submit import submit
from onboardkit.matching.decide import APPROVED, decide, waiting
from onboardkit.matching.store import run_match
from onboardkit.standardize.apply import rebuild, standardize
from onboardkit.workbook.changes import changes, render
from tests.review.test_queue import engine

__all__ = ["engine"]


def cell(exports: str, file: str, sheet: str, row: int, column: str) -> str:
    """The text of a cell of a file as sent, found by its column header."""
    path = f"{exports}/{file}"
    if file.endswith(".xlsx"):
        rows = [
            ["" if v is None else str(v) for v in r]
            for r in openpyxl.load_workbook(path, data_only=True)[sheet].iter_rows(values_only=True)
        ]
    else:
        with open(path, encoding="utf-8-sig", newline="") as handle:
            rows = list(csv.reader(handle))
    header = next(r for r in rows if column in [v.strip() for v in r])
    return rows[row - 1][[v.strip() for v in header].index(column)]


@pytest.mark.db
def test_every_balance_and_cleaned_value_is_in_the_cell_it_names(
    engine: Engine, sample_dataset: DatasetResult
) -> None:
    exports = sample_dataset.path / "exports"
    submission, _ = submit(engine, exports, "Firm")
    standardize(engine, "Firm", submission.id)
    made = changes(engine, "Firm")

    accounts = [
        a
        for h in (*made.summary.households, made.summary.unassigned)
        for a in (*h.accounts, *h.closed)
    ]
    assert [r[1] for r in made.figures] == [a.number for a in accounts]
    assert [r[2] for r in made.figures] == [a.balance for a in accounts]
    for _, _, balance, _, written, _, file, sheet, row, column in made.figures:
        if balance is not None:
            said = cell(str(exports), str(file), str(sheet), int(str(row)), str(column))
            assert float(said.replace("$", "").replace(",", "")) == float(
                str(written).replace("$", "").replace(",", "")
            )

    counted = [r[2] for r in made.figures if r[3] == "yes" and r[2] is not None]
    assert sum(counted) == made.summary.total  # type: ignore[arg-type]

    assert made.cleaned
    for *_, sent, used, why in made.cleaned:
        assert why
        assert used != sent or "could not be read" in str(why) or "(" in str(why)
    assert {r[0] for r in made.combined} == {"Account"}  # no pair is decided yet

    run_match(engine, "Firm", submission.id)
    pair = next(
        p
        for p in waiting(engine, "Firm", kind="person").pairs
        if p.verdict == "match" and {p.left.slot, p.right.slot} == {"contact", "owner 1"}
    )
    decide(engine, "Firm", [pair.number], APPROVED, who="Priya")
    rebuild(engine, "Firm")
    after = changes(engine, "Firm")
    person = [r for r in after.combined if r[0] == "Person"]
    assert {r[-1] for r in person} >= {"approved as the same person by a reviewer"}
    assert after.decided[-1][1:3] == ("Priya", "match approved")

    data = render(after)
    assert render(changes(engine, "Firm")) == data
    book = openpyxl.load_workbook(io.BytesIO(data))
    assert book.sheetnames == ["Figures", "Cleaned values", "Combined records", "Decisions"]
    assert str(book["Figures"]["A1"].value).startswith("DRAFT")
