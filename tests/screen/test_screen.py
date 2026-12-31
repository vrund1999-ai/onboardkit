"""A firm's queue can be worked from the screen alone (E30)."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from sqlalchemy import Engine
from streamlit.testing.v1 import AppTest

from onboardkit.datagen.pipeline import DatasetResult
from onboardkit.matching.decide import decisions, waiting
from onboardkit.model.log import history
from onboardkit.screen.run import APP, command, serving
from tests.review.test_queue import engine, matched

__all__ = ["engine"]


def test_the_screen_is_for_this_machine_and_reports_nothing_outward() -> None:
    said = command(8501)
    assert "--server.address=127.0.0.1" in said
    assert "--browser.gatherUsageStats=false" in said


@pytest.fixture
def screen(
    engine: Engine, sample_dataset: DatasetResult, monkeypatch: pytest.MonkeyPatch
) -> Iterator[AppTest]:
    matched(engine, sample_dataset)
    with serving(engine) as url:
        monkeypatch.setenv("ONBOARDKIT_API_URL", url)
        yield AppTest.from_file(str(APP), default_timeout=120).run()


def shown(screen: AppTest) -> str:
    assert not screen.exception, screen.exception
    return "\n".join([t.value for t in screen.text] + [c.value for c in screen.code])


def button(screen: AppTest, label: str):  # type: ignore[no-untyped-def]
    return next(b for b in screen.button if b.label.startswith(label))


def page(screen: AppTest, name: str) -> None:
    screen.sidebar.radio[0].set_value(name).run()


def test_nothing_that_reads_formatting_is_given_a_firms_text() -> None:
    source = APP.read_text(encoding="utf-8")
    assert not [c for c in ("st.table(", "st.write(", "st.markdown(", ".write(") if c in source]


@pytest.mark.db
def test_the_queue_is_worked_from_the_screen(engine: Engine, screen: AppTest) -> None:
    left = len(waiting(engine, "Firm", kind="person").pairs)
    assert f"{left} waiting" in shown(screen)
    assert button(screen, "Same person").disabled  # no name yet
    assert "@" in shown(screen)  # an email of the pair, as plain text
    assert not [m.value for m in screen.markdown if "@" in m.value]

    screen.sidebar.text_input[0].input("Priya").run()
    button(screen, "Same person").click().run()
    assert f"{left - 1} waiting" in shown(screen)
    button(screen, "Different people").click().run()
    assert [d.decision for d in decisions(engine, "Firm")].count("rejected") == 1

    screen.sidebar.text_input[0].input("Sam").run()
    page(screen, "Decided")
    button(screen, "Take this decision back").click().run()
    assert len(decisions(engine, "Firm")) == 1
    page(screen, "Disagreements")
    button(screen, "Confirm the latest").click().run()
    assert "None wait for a lead." in shown(screen)

    page(screen, "Patterns")
    button(screen, "Decide").click().run()
    assert len(decisions(engine, "Firm")) > 1
    button(screen, "Put decisions into the model").click().run()
    assert screen.success and not screen.error, [e.value for e in screen.error]
    assert {e.who for e in history(engine, "Firm")} == {"Priya", "Sam"}
    page(screen, "Mappings")
    assert "Every file matched a known layout." in shown(screen)
