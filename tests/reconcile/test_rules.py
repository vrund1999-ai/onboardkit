"""Whom a firm believes, and how well its sources agree (E34)."""

from __future__ import annotations

import pytest
from sqlalchemy import Engine

from onboardkit.datagen.pipeline import DatasetResult
from onboardkit.ingest.files import SubmissionError
from onboardkit.ingest.submit import find_firm, submit
from onboardkit.model.log import history
from onboardkit.reconcile.find import DIFFERS, MISSING, Finding, Stated, compare, find
from onboardkit.reconcile.health import measure_current, summarize, trend
from onboardkit.reconcile.rules import DEFAULT, change, parse, shown
from onboardkit.standardize.apply import standardize
from tests.review.test_queue import engine

__all__ = ["engine"]

CRM_FIRST = ("crm", "custodian", "book_of_business")


def test_the_order_given_decides_whose_value_is_believed() -> None:
    stated = {"balance": {s: Stated(v, v, s) for s, v in (("custodian", "100"), ("crm", "200"))}}
    present = {"custodian": "c", "crm": "r"}
    delivered = frozenset(present)

    [by_default] = compare("A1", delivered, present, stated)
    assert (by_default.believed, by_default.source) == ("custodian", "crm")
    [changed] = compare("A1", delivered, present, stated, order=CRM_FIRST)
    assert (changed.believed, changed.believed_value, changed.source) == ("crm", "200", "custodian")


def test_an_order_names_every_source_once() -> None:
    assert parse("CRM, custodian,book_of_business") == CRM_FIRST
    assert parse("default") == DEFAULT
    for wrong in ("crm", "crm,crm,custodian", "crm,custodian,payroll"):
        with pytest.raises(SubmissionError):
            parse(wrong)


def test_health_counts_what_stands_against_each_source() -> None:
    findings = [
        Finding(MISSING, "A1", "", "crm", "custodian"),
        Finding(DIFFERS, "A2", "balance", "crm", "custodian", "1", "9"),
        Finding(DIFFERS, "A3", "balance", "crm", "custodian", "1", "1", material=False),
    ]
    agreeing, sources = summarize(findings, frozenset({"crm", "custodian"}), DEFAULT, 5)
    assert agreeing == 3  # A3 differs only by rounding
    assert sources == [
        {"source": "custodian", "lacks": 0, "differs": 0, "rounding": 0, "stale": 0},
        {"source": "crm", "lacks": 1, "differs": 1, "rounding": 1, "stale": 0},
    ]


@pytest.mark.db
def test_a_new_rule_changes_the_list_and_is_recorded(
    engine: Engine, sample_dataset: DatasetResult
) -> None:
    number = submit(engine, sample_dataset.path / "exports", "Birch")[0].id
    assert trend(engine, "Birch") == []
    standardize(engine, "Birch", number)

    [first] = trend(engine, "Birch")
    assert (first.submission_id, first.order) == (number, DEFAULT)
    assert 0 < first.agreeing <= first.accounts
    assert {f.believed for f in find(engine, "Birch") if f.kind == DIFFERS} >= {"custodian"}

    assert (
        change(engine, "Birch", ",".join(CRM_FIRST), "Priya", "the CRM is kept daily") == CRM_FIRST
    )
    assert shown(engine, "Birch") == CRM_FIRST
    assert {f.believed for f in find(engine, "Birch") if f.kind == DIFFERS} >= {"crm"}
    with engine.begin() as connection:
        measure_current(connection, find_firm(connection, "Birch"))
    [measured] = trend(engine, "Birch")  # replaced, not added
    assert measured.order == CRM_FIRST

    entry = history(engine, "Birch")[-1]
    assert (entry.action, entry.who) == ("source order set", "Priya")
    standardize(engine, "Birch", number)
    assert shown(engine, "Birch") == CRM_FIRST
