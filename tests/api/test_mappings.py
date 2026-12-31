"""Mappings can be reviewed through the API, and nothing a reviewer does is missing (E29-S3)."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from typer.main import get_command

from onboardkit.api.app import create_app
from onboardkit.cli import app as cli
from onboardkit.datagen.pipeline import DatasetResult
from tests.mapping.test_mapping import datasets, engine, mappings_from_keys, submitted

__all__ = ["datasets", "engine"]

FIRM = "/firms/{firm}"
FILE = FIRM + "/submissions/{submission}"
# Each command a reviewer uses, and the route that does the same.
ROUTES = {
    ("review", "list"): ("get", FIRM + "/queue"),
    ("review", "show"): ("get", FIRM + "/pairs/{number}"),
    ("review", "patterns"): ("get", FIRM + "/patterns"),
    ("review", "approve-all"): ("post", FIRM + "/patterns/{rule}"),
    ("review", "reject-all"): ("post", FIRM + "/patterns/{rule}"),
    ("review", "split"): ("post", FIRM + "/split"),
    ("review", "conflicts"): ("get", FIRM + "/conflicts"),
    ("review", "confirm"): ("post", FIRM + "/conflicts/{number}/confirm"),
    ("merge", "waiting"): ("get", FIRM + "/pairs"),
    ("merge", "decisions"): ("get", FIRM + "/decisions"),
    ("merge", "approve"): ("post", FIRM + "/pairs/decide"),
    ("merge", "reject"): ("post", FIRM + "/pairs/decide"),
    ("merge", "same"): ("post", FIRM + "/decisions"),
    ("merge", "different"): ("post", FIRM + "/decisions"),
    ("merge", "undo"): ("post", FIRM + "/pairs/undo"),
    ("merge", "undo-pair"): ("post", FIRM + "/decisions/undo"),
    ("merge", "apply"): ("post", FIRM + "/apply"),
    ("mapping", "show"): ("get", FILE + "/mappings"),
    ("mapping", "suggest"): ("post", FILE + "/mappings/suggest"),
    ("mapping", "set"): ("post", FILE + "/mapping/set"),
    ("mapping", "approve"): ("post", FILE + "/mapping/approve"),
    ("mapping", "reject"): ("post", FILE + "/mapping/reject"),
    ("mapping", "withdraw"): ("post", FILE + "/mapping/withdraw"),
    ("matches",): ("get", FIRM + "/pairs"),
    ("history",): ("get", FIRM + "/history"),
    ("review", "progress"): ("get", FIRM + "/progress"),
}


def test_every_command_a_reviewer_uses_has_a_route() -> None:
    root = get_command(cli)
    commands = {("matches",), ("history",)}
    for group in ("review", "merge", "mapping"):
        commands |= {(group, name) for name in root.commands[group].commands}  # type: ignore[attr-defined]
    assert commands == set(ROUTES)
    paths = create_app(None).openapi()["paths"]  # type: ignore[arg-type]
    assert [r for r in ROUTES.values() if r[0] not in paths.get(r[1], {})] == []


@pytest.mark.db
def test_an_unfamiliar_file_is_mapped_and_approved_through_the_api(
    engine: Engine, datasets: tuple[DatasetResult, DatasetResult]
) -> None:
    known, unfamiliar = datasets
    number = submitted(engine, unfamiliar, "Web")
    path, (layout, entries) = next(iter(mappings_from_keys(known.path, unfamiliar.path).items()))
    client = TestClient(create_app(engine))
    base = f"/firms/Web/submissions/{number}"

    waiting = {f["path"]: f["state"] for f in client.get(f"{base}/mappings").json()}
    assert waiting[path] == "unmapped"
    described = client.get(f"{base}/mapping", params={"file": path}).json()
    assert layout in described["layouts"] and described["columns"][0]["examples"]
    columns = {e.header: e.to for e in entries}
    body = {"file": path, "layout": layout, "columns": columns, "by": "Priya"}
    proposed = client.post(f"{base}/mapping/set", json=body)
    assert proposed.status_code == 200, proposed.text
    assert proposed.json()["state"] == "proposed"
    named = {"file": path, "by": "Priya"}
    approved = client.post(f"{base}/mapping/approve", json=named)
    assert approved.status_code == 200 and approved.json()["rows"]["data"] > 0, approved.text
    assert client.post(f"{base}/mapping/approve", json=named).status_code == 400
    withdrawn = client.post(f"{base}/mapping/withdraw", json=named).json()
    assert withdrawn == {"withdrawn": path, "model_rebuilt": False}
    client.post(f"{base}/mapping/set", json=body)
    assert client.post(f"{base}/mapping/reject", json=named).status_code == 200
    said = [e["action"] for e in client.get("/firms/Web/history").json()]
    assert said[-3:] == ["mapping withdrawn", "mapping proposed", "mapping rejected"]
