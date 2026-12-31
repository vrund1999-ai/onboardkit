"""Everything a reviewer can see can be read through the API (E29-S1)."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from onboardkit.api.app import create_app
from onboardkit.datagen.pipeline import DatasetResult
from onboardkit.ingest.submit import submit
from onboardkit.matching.decide import APPROVED, decide, waiting
from tests.review.test_queue import engine, matched

pytestmark = pytest.mark.db
__all__ = ["engine"]


@pytest.fixture
def client(engine: Engine, sample_dataset: DatasetResult) -> Iterator[TestClient]:
    matched(engine, sample_dataset)
    with TestClient(create_app(engine)) as found:
        yield found


def test_each_view_can_be_read(engine: Engine, client: TestClient) -> None:
    pair = waiting(engine, "Firm", kind="person").pairs[0]
    decide(engine, "Firm", [pair.number], APPROVED, who="Priya")

    assert [f["name"] for f in client.get("/firms").json()] == ["Firm"]
    queue = client.get("/firms/Firm/queue", params={"limit": 1}).json()
    assert len(queue["pairs"]) == 1
    every = client.get("/firms/Firm/pairs", params={"kind": "person"}).json()["pairs"]
    left = client.get("/firms/Firm/pairs", params={"kind": "person", "waiting": True}).json()
    assert len(left["pairs"]) < len(every)
    shown = client.get(f"/firms/Firm/pairs/{pair.number}").json()
    assert shown["pair"]["number"] == pair.number
    assert all(side["rows"][0]["values"] for side in shown["sides"])
    assert shown["earlier"][0]["who"] == "Priya"
    assert client.get("/firms/Firm/patterns").json()[0]["pairs"] > 0
    assert client.get("/firms/Firm/conflicts").json() == []
    assert client.get("/firms/Firm/decisions").json()[0]["decision"] == "approved"
    assert [e["who"] for e in client.get("/firms/Firm/history").json()] == ["Priya"]


def test_what_is_not_the_firms_is_refused(
    engine: Engine, sample_dataset: DatasetResult, client: TestClient
) -> None:
    number = waiting(engine, "Firm", kind="person").pairs[0].number
    submit(engine, sample_dataset.path / "exports", "Other")
    for path in (f"/firms/Other/pairs/{number}", "/firms/Other/pairs", "/firms/Nobody/queue"):
        answer = client.get(path)
        assert answer.status_code == 400 and answer.json()["error"], (path, answer.text)
    assert client.get("/firms/Other/history").json() == []
    assert client.get("/firms/Firm/pairs/999999999").status_code == 400
    assert client.get("/firms", headers={"host": "elsewhere.example"}).status_code == 400
