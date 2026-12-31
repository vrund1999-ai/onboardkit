"""A value from a mapped file shows the mapping's approval (E31-S2)."""

from __future__ import annotations

import pytest
from sqlalchemy import Engine, select

from onboardkit.datagen.pipeline import DatasetResult
from onboardkit.lineage.values import trace_value
from onboardkit.mapping import store
from onboardkit.model import tables as t
from onboardkit.review.behind import decisions_behind
from onboardkit.standardize.apply import standardize
from tests.mapping.test_mapping import datasets, engine, mappings_from_keys, submitted

pytestmark = pytest.mark.db
__all__ = ["datasets", "engine"]


def test_the_approval_of_each_cited_files_mapping_is_shown(
    engine: Engine, datasets: tuple[DatasetResult, DatasetResult]
) -> None:
    known, unfamiliar = datasets
    number = submitted(engine, unfamiliar, "Mapped")
    for path, (layout, entries) in mappings_from_keys(known.path, unfamiliar.path).items():
        store.propose(engine, "Mapped", number, path, layout, entries, who="Priya")
        store.approve(engine, "Mapped", number, path, who="Priya")
    standardize(engine, "Mapped", number)
    with engine.connect() as connection:
        account = connection.execute(select(t.account.c.account_number).limit(1)).scalar_one()

    trace = trace_value(engine, "Mapped", "account", account)
    cited = {origin.file for origin in trace.origins}
    behind = decisions_behind(engine, "Mapped", trace)
    approved = {e.subject.split(" ")[2] for e in behind if e.action == "mapping approved"}
    assert cited and approved == cited
