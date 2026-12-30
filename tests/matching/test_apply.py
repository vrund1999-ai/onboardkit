"""Approved matches take effect when the model is built, and can be taken back (E22-S2)."""

from __future__ import annotations

from typing import Any

import pytest
from sqlalchemy import Engine, func, select
from typer.testing import CliRunner

from onboardkit.cli import app
from onboardkit.datagen.pipeline import DatasetResult
from onboardkit.lineage.values import trace_value
from onboardkit.matching.decide import decide_by_hand, reference
from onboardkit.matching.mentions import Mention, mentions
from onboardkit.model import tables as t
from onboardkit.standardize.apply import rebuild
from tests.mapping.test_mapping import engine
from tests.matching.test_judge import matched

pytestmark = pytest.mark.db
__all__ = ["engine"]


def snapshot(engine: Engine) -> dict[str, Any]:
    """The model without its ids, which every build assigns anew."""
    client, account, owner = t.client.c, t.account.c, t.account_owner.c
    alias, origin = t.alias.c, t.value_origin.c
    with engine.connect() as connection:
        keys: dict[int, list[str]] = {}
        for row in connection.execute(select(alias.client_id, alias.source_key)):
            if row.client_id is not None:
                keys.setdefault(row.client_id, []).append(row.source_key)
        owners = select(account.account_number, owner.client_id).join(
            t.account_owner, owner.account_id == account.id
        )
        return {
            "clients": sorted(
                sorted(keys[i]) for i in connection.execute(select(client.id)).scalars()
            ),
            "owners": sorted((n, min(keys[c])) for n, c in connection.execute(owners)),
            "origins": sorted(
                (r.source_record_id, r.fact, r.chosen)
                for r in connection.execute(
                    select(origin.source_record_id, origin.fact, origin.chosen)
                )
            ),
            "records": connection.execute(
                select(func.count()).select_from(t.source_record)
            ).scalar_one(),
        }


def found(engine: Engine, number: int) -> list[Mention]:
    with engine.connect() as connection:
        return mentions(connection, "Firm", number)


def contacts(people: list[Mention]) -> list[Mention]:
    return [m for m in people if m.kind == "person" and m.slot == "contact" and m.accounts]


def unlinked_owner(people: list[Mention], contact: Mention) -> Mention:
    """A custodian owner of an account the contact is not linked to."""
    linked = {a.value for a in contact.accounts}
    return next(m for m in people if m.slot == "owner 1" and m.accounts[0].value not in linked)


def test_approved_pairs_merge_and_rejecting_takes_them_apart(
    engine: Engine, sample_dataset: DatasetResult
) -> None:
    number = matched(engine, sample_dataset)
    before = snapshot(engine)
    people = found(engine, number)
    one, two = contacts(people)[:2]
    owner = unlinked_owner(people, one)

    def say(left: Mention, right: Mention, decision: str) -> None:
        decide_by_hand(engine, "Firm", reference(left), reference(right), decision)

    say(one, two, "approved")
    say(one, owner, "approved")
    assert snapshot(engine) == before  # deciding alone changes nothing
    done = rebuild(engine, "Firm")[1].applied
    assert (done.contacts_combined, done.owners_added, done.left) == (1, 1, 0)

    after = snapshot(engine)
    ids = [one.facts["contact_key"].value, two.facts["contact_key"].value]
    assert len(after["clients"]) == len(before["clients"]) - 1
    assert sorted(ids) in after["clients"]
    assert after["records"] == before["records"]
    account = owner.accounts[0].value
    assert (account, min(ids)) in after["owners"]
    for key in ids:  # either id finds the one client, and every origin is kept
        assert trace_value(engine, "Firm", "client", key).origins
    traced = trace_value(engine, "Firm", "account", account).origins
    assert any(
        o.fact == "owners" and (o.row_number, o.file) == (owner.row_number, owner.file)
        for o in traced
    )

    say(one, two, "rejected")
    say(one, owner, "rejected")
    rebuild(engine, "Firm")
    assert snapshot(engine) == before


def test_a_book_adult_is_not_made_an_owner(engine: Engine, sample_dataset: DatasetResult) -> None:
    number = matched(engine, sample_dataset)
    before = snapshot(engine)
    people = found(engine, number)
    contact = contacts(people)[0]
    linked = {a.value for a in contact.accounts}
    adult = next(m for m in people if m.slot == "adult 1" and m.accounts[0].value not in linked)
    decide_by_hand(engine, "Firm", reference(contact), reference(adult), "approved")

    done = rebuild(engine, "Firm")[1].applied
    assert (done.contacts_combined, done.owners_added, done.left) == (0, 0, 0)
    assert snapshot(engine) == before


def test_a_rejection_keeps_two_groups_apart_and_households_are_left(
    engine: Engine, sample_dataset: DatasetResult
) -> None:
    number = matched(engine, sample_dataset)
    before = snapshot(engine)
    people = found(engine, number)
    one, two, three = contacts(people)[:3]
    for left, right, decision in (
        (one, three, "rejected"),
        (one, two, "approved"),
        (two, three, "approved"),
    ):
        decide_by_hand(engine, "Firm", reference(left), reference(right), decision)
    households = [m for m in people if m.kind == "household"][:2]
    decide_by_hand(engine, "Firm", reference(households[0]), reference(households[1]), "approved")

    done = rebuild(engine, "Firm")[1].applied
    assert (done.contacts_combined, done.owners_added, done.left) == (1, 0, 2)
    assert len(snapshot(engine)["clients"]) == len(before["clients"]) - 1


def test_the_command_says_what_it_did_and_needs_a_model(
    engine: Engine,
    sample_dataset: DatasetResult,
    monkeypatch: pytest.MonkeyPatch,
    test_database_url: str,
) -> None:
    number = matched(engine, sample_dataset)
    monkeypatch.setenv("ONBOARDKIT_DATABASE_URL", test_database_url)
    one, two = contacts(found(engine, number))[:2]
    decide_by_hand(engine, "Firm", reference(one), reference(two), "approved")

    result = CliRunner().invoke(app, ["merge", "apply", "--firm", "Firm"])
    assert result.exit_code == 0, result.output
    assert "1 contacts combined into another, 0 account owners added" in result.output
    result = CliRunner().invoke(app, ["merge", "apply", "--firm", "Nobody"])
    assert result.exit_code == 1, result.output
