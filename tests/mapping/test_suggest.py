"""The service proposes, a person approves; without the service nothing is lost (E19-S2)."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import anthropic
import pytest
from sqlalchemy import Engine, select
from typer.testing import CliRunner

from onboardkit.cli import app
from onboardkit.datagen.pipeline import DatasetResult
from onboardkit.mapping import store, suggest
from onboardkit.mapping.document import write
from onboardkit.model import tables as t
from onboardkit.model.thresholds import change
from tests.assist.test_client import block
from tests.mapping.test_mapping import datasets, engine, mappings_from_keys, submitted

pytestmark = pytest.mark.db
__all__ = ["datasets", "engine"]  # fixtures shared with the tests of mapping by hand


class Service:
    """Answers as the column key says, and remembers what it was sent."""

    def __init__(self, known: Path, unfamiliar: Path) -> None:
        answers = mappings_from_keys(known, unfamiliar).values()
        self.layouts = {
            frozenset(e.header for e in entries): (layout, {e.header: e.to for e in entries})
            for layout, entries in answers
        }
        self.sent: list[str] = []
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))

    def _create(self, **request: Any) -> Any:
        self.sent.append(request["system"] + request["messages"][0]["content"])
        columns = json.loads(request["messages"][0]["content"])["columns"]
        headers = frozenset(column["header"] for column in columns)
        layout, meaning = self.layouts[headers]
        answer = {
            "layout": layout,
            "columns": [
                {
                    "position": column["position"],
                    "column": meaning[column["header"]],
                    "confidence": 0.9,
                    "reason": "as the key says",
                }
                for column in columns
            ],
        }
        return SimpleNamespace(stop_reason="end_turn", content=[block("text", json.dumps(answer))])


@pytest.fixture
def live(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ONBOARDKIT_AI", "live")


def test_every_unmapped_file_gets_a_proposal_and_nothing_is_applied(
    engine: Engine, datasets: tuple[DatasetResult, DatasetResult], live: None
) -> None:
    known, unfamiliar = datasets
    number = submitted(engine, unfamiliar, "New")
    service = Service(known.path, unfamiliar.path)

    asked = suggest.suggest_submission(engine, "New", number, service)
    assert [a.proposed for a in asked] == [True] * 5
    states = store.overview(engine, "New", number)
    assert {f.state for f in states} == {"proposed"}
    with engine.connect() as connection:
        assert set(connection.execute(select(t.submission_file.c.layout)).scalars()) == {None}
    shown = write(engine, "New", number, "custodian/custodian_accounts.csv")
    assert "[0.90: as the key says]" in shown
    # Asked once; what is waiting is not asked about again.
    assert suggest.suggest_submission(engine, "New", number, service) == []

    sent = "".join(service.sent)
    for path in (unfamiliar.path / "exports").rglob("*.csv"):
        assert path.name not in sent
    for digits in ("MC143753", "143753"):
        assert digits not in sent

    for file in states:
        store.approve(engine, "New", number, file.path)


@pytest.mark.parametrize(
    ("threshold", "state"), [("0.9", "approved by threshold"), ("0.91", "proposed")]
)
def test_a_suggestion_is_approved_only_when_every_column_reaches_the_threshold(
    engine: Engine,
    datasets: tuple[DatasetResult, DatasetResult],
    live: None,
    threshold: str,
    state: str,
) -> None:
    known, unfamiliar = datasets
    number = submitted(engine, unfamiliar, "New")
    change(engine, "New", mapping=threshold)

    asked = suggest.suggest_submission(engine, "New", number, Service(known.path, unfamiliar.path))
    assert {f.state for f in store.overview(engine, "New", number)} == {state}
    assert all(("; approved" in a.note) is (state != "proposed") for a in asked)


def test_with_the_service_off_or_away_the_command_says_so_and_finishes(
    engine: Engine,
    datasets: tuple[DatasetResult, DatasetResult],
    monkeypatch: pytest.MonkeyPatch,
    test_database_url: str,
) -> None:
    number = submitted(engine, datasets[1], "New")
    monkeypatch.setenv("ONBOARDKIT_DATABASE_URL", test_database_url)
    command = ["mapping", "suggest", str(number), "--firm", "New"]

    monkeypatch.setenv("ONBOARDKIT_AI", "off")
    result = CliRunner().invoke(app, command)
    assert result.exit_code == 0, result.output
    assert result.output.count("no suggestion was made: the AI service is off") == 5

    class Offline:
        def __init__(self) -> None:
            raise anthropic.CredentialsError("none")

    monkeypatch.setenv("ONBOARDKIT_AI", "live")
    monkeypatch.setattr(anthropic, "Anthropic", Offline)
    result = CliRunner().invoke(app, command)
    assert result.exit_code == 0, result.output
    assert result.output.count("no working credential") == 5
    assert {f.state for f in store.overview(engine, "New", number)} == {"unmapped"}


def test_what_cannot_be_is_left_out_of_a_suggestion() -> None:
    column = suggest.SuggestedColumn
    answer = suggest.SuggestedMapping(
        layout="crm_linked_accounts",
        columns=[
            column(position=0, column="contact_id", confidence=0.4, reason="a"),
            column(position=1, column="contact_id", confidence=0.8, reason="b"),
            column(position=2, column="Nope", confidence=7.0, reason="c"),
            column(position=9, column="account_type", confidence=1.0, reason="no such column"),
        ],
    )
    entries = suggest.entries_of(answer, ["A", "B", "C", "D"])
    assert [e.to for e in entries] == [None, "contact_id", None, None]
    assert "taken by a surer column" in str(entries[0].reason)
    assert "not a column" in str(entries[2].reason) and entries[2].confidence == 0.0
    assert entries[3].confidence == 0.0
