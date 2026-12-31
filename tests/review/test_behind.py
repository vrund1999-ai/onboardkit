"""A traced value shows what was decided about its rows (E31-S2)."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from onboardkit.api.app import create_app
from onboardkit.datagen.pipeline import DatasetResult
from onboardkit.lineage.values import trace_value
from onboardkit.matching.decide import decide_by_hand
from onboardkit.review.behind import decisions_behind
from onboardkit.standardize.apply import rebuild
from tests.review.test_queue import engine, matched
from tests.review.test_split import contacts

pytestmark = pytest.mark.db
__all__ = ["engine"]


def test_the_approval_that_combined_two_contacts_is_shown(
    engine: Engine, sample_dataset: DatasetResult
) -> None:
    matched(engine, sample_dataset)
    one, two, three, four = contacts(engine)[:4]
    decide_by_hand(engine, "Firm", one, two, "approved", who="Priya", why="same person")
    decide_by_hand(engine, "Firm", three, four, "approved", who="Sam")
    rebuild(engine, "Firm")
    exports = sample_dataset.path / "exports" / "crm" / "crm_contacts.csv"
    line = exports.read_text("utf-8-sig").splitlines()[int(one.split(":")[1]) - 1]
    contact_id = line.split(",")[0]

    trace = trace_value(engine, "Firm", "client", contact_id)
    behind = decisions_behind(engine, "Firm", trace)
    assert [(e.who, e.why) for e in behind] == [("Priya", "same person")]
    body = TestClient(create_app(engine)).get(f"/firms/Firm/trace/client/{contact_id}").json()
    assert body["origins"] and body["decisions"][0]["who"] == "Priya"
