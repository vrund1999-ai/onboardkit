"""An unfamiliar file is mapped on the screen (E30-S2)."""

from __future__ import annotations

import pytest
from sqlalchemy import Engine
from streamlit.testing.v1 import AppTest

from onboardkit.datagen.pipeline import DatasetResult
from onboardkit.mapping import store
from onboardkit.screen.run import APP, serving
from tests.mapping.test_mapping import datasets, engine, mappings_from_keys, submitted
from tests.screen.test_screen import button, page, shown

pytestmark = pytest.mark.db
__all__ = ["datasets", "engine"]


def test_a_saved_mapping_is_approved_and_withdrawn(
    engine: Engine,
    datasets: tuple[DatasetResult, DatasetResult],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    known, unfamiliar = datasets
    number = submitted(engine, unfamiliar, "Seen")
    # The first file the screen offers, saved as the answer key would have it.
    path = store.overview(engine, "Seen", number)[0].path
    layout, entries = mappings_from_keys(known.path, unfamiliar.path)[path]
    store.propose(engine, "Seen", number, path, layout, entries)

    def state() -> str:
        return next(f.state for f in store.overview(engine, "Seen", number) if f.path == path)

    with serving(engine) as url:
        monkeypatch.setenv("ONBOARDKIT_API_URL", url)
        screen = AppTest.from_file(str(APP), default_timeout=120).run()
        screen.sidebar.text_input[0].input("Priya").run()
        page(screen, "Mappings")
        assert "State: proposed" in shown(screen)
        button(screen, "Approve").click().run()
        assert state() == "approved"
        button(screen, "Withdraw").click().run()
        assert state() == "withdrawn"
        button(screen, "Save").click().run()
        assert state() == "proposed"
