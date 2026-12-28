"""Phone numbers, states, postal codes and one-line addresses (United States)."""

from __future__ import annotations

import re
from typing import NamedTuple

from onboardkit.standardize.names import clean_name
from onboardkit.standardize.result import Result, empty, unreadable

UNSPLIT = "unsplit"

_STATE_NAMES = (
    "AL Alabama,AK Alaska,AZ Arizona,AR Arkansas,CA California,CO Colorado,CT Connecticut,"
    "DE Delaware,DC District of Columbia,FL Florida,GA Georgia,HI Hawaii,ID Idaho,IL Illinois,"
    "IN Indiana,IA Iowa,KS Kansas,KY Kentucky,LA Louisiana,ME Maine,MD Maryland,"
    "MA Massachusetts,MI Michigan,MN Minnesota,MS Mississippi,MO Missouri,MT Montana,"
    "NE Nebraska,NV Nevada,NH New Hampshire,NJ New Jersey,NM New Mexico,NY New York,"
    "NC North Carolina,ND North Dakota,OH Ohio,OK Oklahoma,OR Oregon,PA Pennsylvania,"
    "RI Rhode Island,SC South Carolina,SD South Dakota,TN Tennessee,TX Texas,UT Utah,"
    "VT Vermont,VA Virginia,WA Washington,WV West Virginia,WI Wisconsin,WY Wyoming,"
    # Territories and associated states also have postal codes.
    "AS American Samoa,GU Guam,MP Northern Mariana Islands,PR Puerto Rico,VI Virgin Islands,"
    "FM Federated States of Micronesia,MH Marshall Islands,PW Palau"
)
STATES = dict(entry.split(" ", 1) for entry in _STATE_NAMES.split(","))
_STATE_CODES = {name.lower(): code for code, name in STATES.items()}
_ADDRESS = re.compile(r"(.+?), ?([^,]+), ?([A-Za-z .]+?) (\d{5}(?:-?\d{4})?)")


class Address(NamedTuple):
    street: str
    city: str
    state: str
    postal_code: str


def phone(text: str) -> Result[str]:
    """``(nnn) nnn-nnnn``."""
    value = text.strip()
    if not value:
        return empty()
    digits = re.sub(r"\D", "", value)
    if len(digits) == 11 and digits.startswith("1"):
        digits = digits[1:]
    if not re.fullmatch(r"[\d\s().+-]+", value) or len(digits) != 10:
        return unreadable()
    return Result(f"({digits[:3]}) {digits[3:6]}-{digits[6:]}")


def state(text: str) -> Result[str]:
    """The two-letter code."""
    value = " ".join(text.split())
    if not value:
        return empty()
    if value.upper() in STATES:
        return Result(value.upper())
    code = _STATE_CODES.get(value.lower())
    return Result(code) if code else unreadable()


def postal_code(text: str) -> Result[str]:
    value = text.strip()
    if not value:
        return empty()
    found = re.fullmatch(r"(\d{5})(?:-?(\d{4}))?", value)
    if not found:
        return unreadable()
    return Result(f"{found[1]}-{found[2]}" if found[2] else found[1])


def address_line(text: str) -> Result[Address]:
    """``street, city, ST postal``; any other shape is left for the caller to keep whole."""
    value = " ".join(text.split())
    if not value:
        return empty()
    found = _ADDRESS.fullmatch(value)
    region = state(found[3]).value if found else None
    if not found or not region:
        return Result(None, (UNSPLIT,))
    street, city = clean_name(found[1]), clean_name(found[2])
    code = postal_code(found[4]).value
    assert street.value and city.value and code
    flags = tuple(dict.fromkeys(street.flags + city.flags))
    return Result(Address(street.value, city.value, region, code), flags)
