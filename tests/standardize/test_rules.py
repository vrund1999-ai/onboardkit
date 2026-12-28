"""The rules of each converter, one form at a time."""

from datetime import date
from decimal import Decimal

import pytest

from onboardkit.standardize.amounts import parse_money, parse_quantity
from onboardkit.standardize.categories import category
from onboardkit.standardize.contact import Address, address_line, phone, postal_code, state
from onboardkit.standardize.dates import parse_date
from onboardkit.standardize.identifiers import AccountShape, account_number, account_shape
from onboardkit.standardize.names import Name, clean_name, full_name, name_suffix

REFERENCE = date(2025, 12, 31)


@pytest.mark.parametrize(
    ("text", "value", "flags"),
    [
        ("2025-03-30", date(2025, 3, 30), ()),
        ("20251231", date(2025, 12, 31), ()),
        ("30 Mar 2025", date(2025, 3, 30), ()),
        ("March 30, 2025", date(2025, 3, 30), ()),
        (" 03/30/2025 ", date(2025, 3, 30), ()),
        ("30.03.2025", date(2025, 3, 30), ()),
        ("03/04/1980", date(1980, 3, 4), ("ambiguous_date",)),
        ("04.03.1980", date(1980, 3, 4), ("ambiguous_date",)),
        ("04/04/1980", date(1980, 4, 4), ()),
        ("30/03/2025", date(2025, 3, 30), ("day_first",)),
        ("07/29/21", date(2021, 7, 29), ("two_digit_year",)),
        ("07/29/19", date(2019, 7, 29), ()),
        ("07/29/85", date(1985, 7, 29), ()),
        ("03/04/25", date(2025, 3, 4), ("ambiguous_date", "two_digit_year")),
        ("", None, ()),
        ("soon", None, ("unreadable",)),
        ("02/30/2025", None, ("unreadable",)),
        ("2025-0330", None, ("unreadable",)),
        ("30 Smarch 2025", None, ("unreadable",)),
    ],
)
def test_dates(text: str, value: date | None, flags: tuple[str, ...]) -> None:
    assert parse_date(text, REFERENCE) == (value, flags)


@pytest.mark.parametrize(
    ("text", "value", "flags"),
    [
        ("1,234.50", "1234.50", ()),
        ("$1,577,400.00", "1577400.00", ()),
        ("$89k", "89000.00", ()),
        ("$205.2k", "205200.00", ()),
        ("~134000.0", "134000.00", ("approximate",)),
        ("(1,234.50)", "-1234.50", ()),
        ("-$5", "-5.00", ()),
        ("2.005", "2.00", ("rounded",)),
    ],
)
def test_money(text: str, value: str, flags: tuple[str, ...]) -> None:
    assert parse_money(text) == (Decimal(value), flags)


@pytest.mark.parametrize("text", ["n/a", "1,23.00", "12abc", "$", "1.2.3", "--1"])
def test_text_that_is_not_an_amount_gives_no_value(text: str) -> None:
    assert parse_money(text) == (None, ("unreadable",))


def test_quantities_keep_six_places() -> None:
    assert parse_quantity("1,077.8500").value == Decimal("1077.850000")


def test_account_numbers_are_padded_only_with_custodian_evidence() -> None:
    shape = account_shape(["MC143753", "MC-151672", "MC6924", "", "n/a"])
    assert shape == AccountShape("MC", 6)
    assert account_number(" mc 006-924 ", shape) == ("MC006924", ())
    assert account_number("MC6924", shape) == ("MC006924", ("padded",))
    assert account_number("MC6924", None) == ("MC6924", ())
    assert account_number("XY12", shape) == ("XY12", ())
    assert account_number("see file", shape) == (None, ("unreadable",))
    assert account_shape(["MC1", "XY2"]) is None and account_shape([]) is None


def test_unknown_categories_are_flagged() -> None:
    assert category("account_type", "individual  brokerage") == ("individual", ())
    assert category("account_type", "IRA") == ("ira", ("imprecise",))
    assert category("account_type", "Trust") == (None, ("unknown_category",))
    assert category("account_status", " ") == (None, ())


@pytest.mark.parametrize(
    ("text", "value"),
    [
        ("BENSON", "Benson"),
        ("o'brien-smith", "O'Brien-Smith"),
        ("McConnell", "McConnell"),
        ("DeLeon", "DeLeon"),
        ("  Garcia. ", "Garcia"),
        ("K.", "K."),
        ("Van  Dyke", "Van Dyke"),
    ],
)
def test_names_are_recased_only_when_one_case(text: str, value: str) -> None:
    assert clean_name(text) == (value, ())


def test_mc_names_that_were_recased_are_flagged() -> None:
    assert clean_name("MCCONNELL") == ("Mcconnell", ("recased",))


def test_full_names_and_suffixes() -> None:
    assert full_name("ARNOLD, WESLEY V") == (Name("Wesley", "V", "Arnold", None), ())
    assert full_name("SMITH, JOHN A JR.") == (Name("John", "A", "Smith", "Jr."), ())
    assert full_name("Wesley Arnold iii") == (
        Name("Wesley", None, "Arnold", "III"),
        ("order_assumed",),
    )
    assert full_name("Arnold") == full_name("Arnold,") == (None, ("unreadable",))
    assert name_suffix("jr") == ("Jr.", ())
    assert name_suffix("Esq") == ("Esq", ("unknown_suffix",))


@pytest.mark.parametrize(
    "text", ["(743) 555-0120", "1-743-555-0120", "743.555.0120", "+1 743 555 0120", "7435550120"]
)
def test_phone_styles(text: str) -> None:
    assert phone(text) == ("(743) 555-0120", ())


def test_states_postal_codes_and_addresses() -> None:
    assert state("new  mexico") == state("nm") == ("NM", ())
    assert state("Narnia") == phone("555-0120") == postal_code("2139") == (None, ("unreadable",))
    assert postal_code("021391234").value == "02139-1234"
    assert address_line("92017 Daniel Road Suite 681, Stewartfurt, WA 95727").value == Address(
        "92017 Daniel Road Suite 681", "Stewartfurt", "WA", "95727"
    )
    assert address_line("PO Box 5 Stewartfurt WA") == (None, ("unsplit",))
