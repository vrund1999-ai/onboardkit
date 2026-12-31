"""Accounts a source lacks and facts stated differently (E32)."""

from __future__ import annotations

import pytest
from sqlalchemy import Engine
from typer.testing import CliRunner

from onboardkit.cli import app
from onboardkit.datagen.pipeline import DatasetResult
from onboardkit.evaluate.exceptions import score_exceptions
from onboardkit.ingest.files import SubmissionError
from onboardkit.ingest.submit import submit
from onboardkit.reconcile.find import (
    DIFFERS,
    MISSING,
    STALE,
    Stated,
    compare,
    find,
    is_material,
)
from onboardkit.reconcile.people import gaps
from onboardkit.reconcile.sheets import Contact, Person, Sheets, book_status
from onboardkit.standardize.apply import standardize
from tests.review.test_queue import engine

__all__ = ["engine"]

ALL = frozenset({"custodian", "crm", "book_of_business"})


def stated(value: str) -> Stated:
    return Stated(value, value, "a row")


def test_a_source_that_lacks_an_account_is_named() -> None:
    present = {"custodian": "row 1"}
    found = compare("A1", ALL, present, {})
    assert [(f.kind, f.source, f.believed) for f in found] == [
        (MISSING, "crm", "custodian"),
        (MISSING, "book_of_business", "custodian"),
    ]
    assert [f.source for f in compare("A1", ALL, present, {}, closed=True)] == ["crm"]
    assert compare("A1", frozenset({"custodian"}), present, {}) == []


def test_the_custodian_is_believed_and_the_crm_before_the_book() -> None:
    present = dict.fromkeys(ALL, "row")
    said = {"balance": {"book_of_business": stated("90.00"), "custodian": stated("100.00")}}
    (found,) = compare("A1", ALL, present, said)
    assert (found.kind, found.source, found.believed_value, found.value) == (
        DIFFERS,
        "book_of_business",
        "100.00",
        "90.00",
    )
    said = {"type": {"book_of_business": stated("joint"), "crm": stated("individual")}}
    (found,) = compare("A1", ALL, present, said)
    assert (found.believed, found.source) == ("crm", "book_of_business")


def test_plain_ira_agrees_with_the_kinds_of_ira_it_covers() -> None:
    present = dict.fromkeys(ALL, "row")
    said = {"type": {"custodian": stated("rollover_ira"), "book_of_business": stated("ira")}}
    assert compare("A1", ALL, present, said) == []
    said = {"type": {"custodian": stated("roth_ira"), "book_of_business": stated("ira")}}
    assert len(compare("A1", ALL, present, said)) == 1


def test_small_balance_differences_are_marked_as_within_tolerance() -> None:
    assert not is_material("balance", "500.00", "501.00")
    assert is_material("balance", "500.00", "501.01")
    assert not is_material("balance", "100000.00", "100100.00")
    assert is_material("balance", "100000.00", "100100.01")


@pytest.mark.db
def test_the_sample_dataset_is_reconciled_as_its_answer_key_says(
    engine: Engine,
    sample_dataset: DatasetResult,
    monkeypatch: pytest.MonkeyPatch,
    test_database_url: str,
) -> None:
    number, _ = submit(engine, sample_dataset.path / "exports", "Firm")
    with pytest.raises(SubmissionError, match="standardize"):
        find(engine, "Firm")
    standardize(engine, "Firm", number.id)

    scores = score_exceptions(engine, "Firm", sample_dataset.path)
    for kind in scores.kinds:
        assert kind.extra == (), kind
        assert kind.found >= kind.expected - 1, kind
    assert sum(kind.found for kind in scores.kinds) > 0

    monkeypatch.setenv("ONBOARDKIT_DATABASE_URL", test_database_url)
    shown = CliRunner().invoke(app, ["reconcile", "show", "--firm", "Firm"])
    assert shown.output.startswith(f"{len(find(engine, 'Firm'))} open exceptions"), shown.output
    scored = CliRunner().invoke(
        app, ["score-exceptions", str(sample_dataset.path), "--firm", "Firm"]
    )
    assert "not looked for" in scored.output, scored.output


def test_status_registration_and_ownership_are_compared_and_a_book_only_account_is_stale() -> None:
    delivered = frozenset({"custodian", "crm", "book_of_business"})
    everywhere = {source: source for source in delivered}
    stated = {
        name: {"custodian": Stated(ours, ours, "c"), source: Stated(theirs, theirs, "b")}
        for name, source, ours, theirs in (
            ("status", "book_of_business", "open", "closed"),
            ("registration", "book_of_business", "A & B", "A"),
            ("ownership", "crm", "2 owners", "1 of 2 linked"),
        )
    }
    found = compare("A1", delivered, everywhere, stated)
    assert [f.field for f in found] == ["status", "registration", "ownership"]
    assert all(f.material for f in found)

    held = {"book_of_business": "Archive row 6"}
    closed = {"status": {"book_of_business": Stated("closed", "", "b")}}
    [stale] = compare("A2", delivered, held, closed)
    assert (stale.kind, stale.source, stale.where) == (STALE, "book_of_business", "Archive row 6")
    still_open = compare("A2", delivered, held, {})
    assert [f.source for f in still_open] == ["custodian", "crm"]


def test_a_closed_account_is_missed_in_a_book_only_when_its_archive_was_read() -> None:
    delivered = frozenset({"custodian", "book_of_business"})
    held = {"custodian": "c"}
    assert compare("A1", delivered, held, {}, closed=True) == []
    assert [f.source for f in compare("A1", delivered, held, {})] == ["book_of_business"]


def test_a_book_says_an_account_is_closed_by_its_note_or_its_sheet() -> None:
    assert book_status("Closed per client", archived=False) == "closed"
    assert book_status("Active - do not close", archived=True) == "open"
    assert book_status("", archived=True) == "closed"
    assert book_status("Sole owner: A", archived=False) == "open"


def test_people_and_households_the_crm_or_book_lacks_are_listed() -> None:
    jo = Contact("Joshua", "Ray", "1 Elm St", "H1", "Ray Household", "crm row 2")
    read = Sheets(
        contacts={"C1": jo},
        linked={"A1": {"C1": "crm row 9"}},
        named={
            # a shortened or swapped name is the same person; Amy Poe is nobody the CRM has
            "A1": ([Person("Josh", "Ray")], "c2"),
            "A2": ([Person("Ray", "Joshua")], "c3"),
            "A3": ([Person("Amy", "Poe")], "c4"),
        },
        streets={"A1": "1 Elm St, X", "A2": "1 Elm St, X", "A3": "9 Oak Rd, Y"},
        listed={"A3": "book row 4"},
    )
    found = gaps(read, frozenset({"custodian", "crm", "book_of_business"}))
    assert {(g.kind, g.source, g.accounts) for g in found} == {
        ("person", "crm", ("A3",)),
        ("household", "crm", ("A3",)),
        ("household", "book_of_business", ("A1", "A2")),
    }
