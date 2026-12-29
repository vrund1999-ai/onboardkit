"""The matching rules, one case at a time (E20-S2)."""

# ruff: noqa: E501  (the rule table reads best one case to a line)

from __future__ import annotations

import itertools

import pytest

from onboardkit.matching.groups import match
from onboardkit.matching.mentions import Fact, Mention
from onboardkit.matching.names import Like, compare
from onboardkit.matching.rules import Candidate, Context, compare_people

_records = itertools.count(1)


def person(
    first: str,
    last: str,
    accounts: tuple[str, ...] = (),
    record: int | None = None,
    slot: str = "contact",
    **facts: str,
) -> Mention:
    number = record if record is not None else next(_records)
    said = {"first_name": first, "last_name": last, **facts}
    return Mention(
        "person",
        number,
        slot,
        "crm",
        "f.csv",
        None,
        number,
        {name: Fact(value, number, name) for name, value in said.items() if value},
        tuple(Fact(account, number, "account") for account in accounts),
    )


def judged(left: Mention, right: Mention) -> Candidate:
    return compare_people(left, right, Context(frozenset(), {}))


@pytest.mark.parametrize(
    ("left", "right", "expected"),
    [
        ("O'Neil", "ONEIL", Like.SAME),
        ("M.", "Mary", Like.INITIAL),
        ("Cline", "Cline-Howard", Like.NEAR),
        ("Stephanie", "Stephanei", Like.NEAR),
        ("Holt", "Hoqlt", Like.NEAR),
        ("Ann", "Anna", Like.DIFFERENT),  # too short to call a slip
        ("Timothy", "Timmy", Like.DIFFERENT),
    ],
)
def test_names(left: str, right: str, expected: Like) -> None:
    assert compare(left, right) is expected is compare(right, left)


HOME = {"street": "9 Elm Road", "postal_code": "10001"}


@pytest.mark.parametrize(
    ("left", "right", "rule", "verdict"),
    [
        (person("Ann", "Lee", ("A1",)), person("Ann", "Lee", ("A1",)), "name_and_identifier", "match"),
        (person("Ann", "Lee", **HOME), person("ANN", "LEE", **HOME), "name_and_address", "match"),
        (person("Ann", "Lee"), person("Ann", "Lee"), "name_alone", "uncertain"),
        (person("Ann", "Lee", ("A1",)), person("Lee", "Ann", ("A1",)), "swapped_name_and_fact", "match"),
        (person("Ann", "Lee", ("A1",)), person("A.", "Lee", ("A1",)), "initial_and_fact", "uncertain"),
        (person("Ann", "Lee", **HOME), person("Ann", "Park", **HOME), "near_name_and_fact", "uncertain"),
        (person("Ann", "Lee"), person("Ann", "Lee-Park"), "near_name_alone", "uncertain"),
        (person("William", "Lee", ("A1",)), person("Bill", "Lee", ("A1",)), "other_first_name_and_fact", "uncertain"),
        (person("Ann", "Lee", **HOME), person("Sam", "Park", **HOME), "nothing_in_favor", "different"),
        (
            person("Ann", "Lee", ("A1",), date_of_birth="1980-01-01"),
            person("Ann", "Lee", ("A1",), date_of_birth="2010-01-01"),
            "strong_conflict",
            "different",
        ),
        (person("Ann", "Lee", ("A1",), suffix="Jr."), person("Ann", "Lee", ("A1",), suffix="Sr."), "strong_conflict", "different"),
    ],
)  # fmt: skip
def test_each_rule(left: Mention, right: Mention, rule: str, verdict: str) -> None:
    found = judged(left, right)
    assert (found.rule, found.verdict) == (rule, verdict)
    assert found.evidence


def test_two_family_members_at_one_address_stay_apart() -> None:
    joint = [
        person("Dana", "Lee", ("A1",), record=900, slot="owner 1", **HOME),
        person("Mary", "Lee", ("A1",), record=900, slot="owner 2", **HOME),
    ]
    others = [person("Dana", "Lee", ("A1",), **HOME), person("Mary", "Lee", ("A1",), **HOME)]
    found = match(joint + others)
    assert sorted(len(members) for members in found.people) == [2, 2]
    named = {(m.record_id, m.slot): m.facts["first_name"].value for m in joint + others}
    assert sorted({named[k] for k in members} for members in found.people) == [{"Dana"}, {"Mary"}]


def test_a_record_without_a_date_of_birth_does_not_join_two_who_differ() -> None:
    father = person("Sam", "Lee", ("A1",), date_of_birth="1950-01-01")
    son = person("Sam", "Lee", ("A1",), date_of_birth="1980-01-01")
    plain = person("Sam", "Lee", ("A1",))
    found = match([father, son, plain])
    assert sorted(len(members) for members in found.people) == [1, 2]


def test_the_order_of_the_input_changes_nothing() -> None:
    people = [person(f, "Lee", ("A1",)) for f in ("Ann", "Ann", "A.", "Anne", "Bo")]
    assert match(people) == match(list(reversed(people)))
