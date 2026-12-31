"""The internal exceptions view (E38)."""

from __future__ import annotations

import io

import openpyxl
import pytest
from sqlalchemy import Engine

from onboardkit.datagen.pipeline import DatasetResult
from onboardkit.ingest.submit import submit
from onboardkit.reconcile.work import ACCEPTED, record, worklist
from onboardkit.standardize.apply import standardize
from onboardkit.workbook.exceptions import INTERNAL, render, view
from tests.review.test_queue import engine

__all__ = ["engine"]


def keys(data: bytes, sheet: str) -> list[str]:
    rows = list(openpyxl.load_workbook(io.BytesIO(data))[sheet].iter_rows(values_only=True))
    start = next(i for i, r in enumerate(rows) if r[0] == "Severity") + 1
    return [str(r[1]) for r in rows[start:]]


@pytest.mark.db
def test_it_holds_what_the_list_does_and_says_it_is_internal(
    engine: Engine, sample_dataset: DatasetResult
) -> None:
    submission, _ = submit(engine, sample_dataset.path / "exports", "Firm")
    standardize(engine, "Firm", submission.id)
    items = worklist(engine, "Firm")
    data = render(view(engine, "Firm"))
    assert keys(data, "Open") == [i.key for i in items]
    assert keys(data, "Closed") == []
    for sheet in openpyxl.load_workbook(io.BytesIO(data)):
        assert sheet["A1"].value == INTERNAL
        assert str(sheet.oddHeader.center.text).startswith(INTERNAL)

    record(engine, "Firm", items[0].key, ACCEPTED, "Priya", "agreed")
    after = render(view(engine, "Firm"))
    assert keys(after, "Closed") == [items[0].key]
    assert keys(after, "Open") == [i.key for i in items[1:]]
    assert render(view(engine, "Firm")) == after
