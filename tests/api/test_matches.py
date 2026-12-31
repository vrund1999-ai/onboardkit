"""Every match decision can be made through the API (E29-S2)."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from onboardkit.matching.decide import decisions, waiting
from onboardkit.model.log import history
from tests.api.test_read import client, engine

pytestmark = pytest.mark.db
__all__ = ["client", "engine"]


def post(client: TestClient, path: str, **body: Any) -> Any:
    answer = client.post(f"/firms/Firm/{path}", json=body)
    assert answer.status_code == 200, (path, answer.text)
    return answer.json()


def test_each_decision_is_made_and_recorded_under_its_reviewer(
    engine: Engine, client: TestClient
) -> None:
    first, second = waiting(engine, "Firm", kind="person").pairs[:2]
    numbers = [first.number, second.number]
    said = post(client, "pairs/decide", numbers=numbers, decision="approved", by="Priya")
    assert said == {"decided": 2}
    named = decisions(engine, "Firm")[0]
    assert post(client, "pairs/undo", numbers=numbers, by="Priya") == {"withdrawn": 2}

    two = {"left": named.left, "right": named.right}
    post(client, "decisions", **two, decision="approved", by="Priya")
    post(client, "decisions/undo", **two, by="Priya")
    post(client, "decisions", **two, decision="approved", by="Priya")
    post(client, "decisions", **two, decision="rejected", by="Sam")
    flag = client.get("/firms/Firm/conflicts").json()[0]["latest"]["number"]
    post(client, f"conflicts/{flag}/confirm", by="Lee")
    assert client.get("/firms/Firm/conflicts").json() == []

    rule = client.get("/firms/Firm/patterns").json()[0]["rule"]
    looked = post(client, f"patterns/{rule}", decision="approved", by="Priya")
    assert looked["chosen"] and looked["decided"] == 0
    assert len(decisions(engine, "Firm")) == 1
    done = post(client, f"patterns/{rule}", decision="approved", by="Priya", go=True)
    assert done["decided"] == len(looked["chosen"])

    built = post(client, "apply")
    assert built["model"]["clients"] > 0
    mention = decisions(engine, "Firm")[-1].left
    assert post(client, "split", mention=mention, by="Sam")["apart_from"]
    assert {e.who for e in history(engine, "Firm")} == {"Priya", "Sam", "Lee"}


def test_without_a_reviewer_or_a_json_body_nothing_changes(
    engine: Engine, client: TestClient
) -> None:
    number = waiting(engine, "Firm", kind="person").pairs[0].number
    path = "/firms/Firm/pairs/decide"
    body = {"numbers": [number], "decision": "approved"}
    for wrong in (body, body | {"by": "  "}, body | {"by": "Sam", "reason": "typo"}):
        assert client.post(path, json=wrong).status_code == 422, wrong
    # A form or a script on another page can send this without asking first; it is not read.
    text = f'{{"numbers": [{number}], "decision": "approved", "by": "x"}}'
    answer = client.post(path, content=text, headers={"content-type": "text/plain"})
    assert answer.status_code == 422, answer.text
    assert client.post("/firms/Firm/apply").status_code == 422
    assert history(engine, "Firm") == []
