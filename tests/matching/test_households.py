"""Splitting a household text into the people it names (E20-S1)."""

import pytest

from onboardkit.matching.households import UNSPLIT, split_household
from onboardkit.standardize.names import ORDER_ASSUMED


def people(text: str) -> list[str]:
    return [" ".join(part for part in adult if part) for adult in split_household(text).adults]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Bradley, Dakota", ["Dakota Bradley"]),
        ("Bradley, Dakota & Mary", ["Dakota Bradley", "Mary Bradley"]),
        ("Bradley, Dakota & M.", ["Dakota Bradley", "M. Bradley"]),
        ("Austin, Teresa & Matthew Shepard", ["Teresa Austin", "Matthew Shepard"]),
        ("Austin, Teresa A. & Matthew", ["Teresa A. Austin", "Matthew Austin"]),
        ("Austin, Matthew Jr.", ["Matthew Austin Jr."]),
        ("Grant Cordova", ["Grant Cordova"]),
        ("Michael & Deanna Woods", ["Michael Woods", "Deanna Woods"]),
        ("Teresa & Matthew Shepard Austin", ["Teresa Austin", "Matthew Shepard"]),
        ("  Holt ,  Stephanie  &  Kevin ", ["Stephanie Holt", "Kevin Holt"]),
    ],
)
def test_the_known_shapes_are_split(text: str, expected: list[str]) -> None:
    assert people(text) == expected


def test_a_name_without_its_comma_says_that_the_order_is_assumed() -> None:
    assert split_household("Michael & Deanna Woods").flags == (ORDER_ASSUMED,)
    assert split_household("Woods, Michael").flags == ()


@pytest.mark.parametrize(
    "text",
    [
        "",
        "Bradley",
        "The Bradley Family Trust",
        "Bradley, Dakota & Mary & Sam",
        "Bradley, Dakota, Mary",
        "Bradley, ",
        ", Dakota",
        "Bradley, Dakota & ",
        "Bradley 2 Trust",
        "Bradley (old)",
        "Dakota & Mary Ann Lee Bradley",
    ],
)
def test_anything_else_is_kept_whole(text: str) -> None:
    assert split_household(text) == ((), (UNSPLIT,))
