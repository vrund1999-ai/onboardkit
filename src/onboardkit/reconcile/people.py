"""People and households one source holds and another lacks (E35-S4).

The model's clients come from the CRM, so these are read from the files: the owners the custodian
names, the contacts and links of the CRM, and the accounts the book lists. Only people who own an
account can be seen.
"""

from __future__ import annotations

from dataclasses import dataclass

from onboardkit.matching.names import Like, compare, plain
from onboardkit.reconcile.sheets import BOOK, Contact, Person, Sheets

PERSON, HOUSEHOLD = "person", "household"


@dataclass(frozen=True)
class Gap:
    subject: str  # who is lacking, by name
    kind: str  # PERSON or HOUSEHOLD
    source: str  # who lacks them
    believed: str  # who has them
    where: str
    accounts: tuple[str, ...]  # the accounts that show they exist


def _shortened(left: str, right: str) -> bool:
    """One first name is the start of the other, as Josh is of Joshua."""
    short, long = sorted((plain(left), plain(right)), key=len)
    return len(short) >= 3 and long.startswith(short)


def _same_person(owner: Person, contact: Contact) -> bool:
    """Loosely, so that a slip is not reported as a person nobody has. Nicknames that are not the
    start of the name are not known here."""
    swapped = (contact.last, contact.first)  # a CRM with the two names in each other's columns
    return any(
        compare(owner.last, last) != Like.DIFFERENT
        and (compare(owner.first, first) != Like.DIFFERENT or _shortened(owner.first, first))
        for first, last in ((contact.first, contact.last), swapped)
    )


def _address(text: str) -> str:
    return plain(text.split(",")[0])


def gaps(read: Sheets, delivered: frozenset[str]) -> list[Gap]:
    """The gaps the custodian's and the CRM's files show."""
    if "crm" not in delivered or not read.contacts:
        return []
    contacts = list(read.contacts.values())
    by_street = {_address(c.street): c.household for c in contacts if c.street and c.household}
    unknown: dict[tuple[str, str], tuple[Person, str, list[str]]] = {}
    households: dict[str, list[str]] = {}  # a CRM household to its accounts
    strangers: dict[str, tuple[str, str, list[str]]] = {}  # an address the CRM knows nothing of
    for number, (owners, where) in read.named.items():
        linked = [read.contacts[c] for c in read.linked.get(number, {}) if c in read.contacts]
        matched: list[Contact] = []
        for owner in owners:
            found = [c for c in contacts if _same_person(owner, c)]
            matched += found
            if not found and len(linked) < len(owners):
                key = plain(owner.first), plain(owner.last)
                unknown.setdefault(key, (owner, where, []))[2].append(number)
        known = [c.household for c in (*linked, *matched) if c.household]
        street = read.streets.get(number, "")
        if known or _address(street) in by_street:
            household = known[0] if known else by_street[_address(street)]
            households.setdefault(household, []).append(number)
        elif owners:
            name = f"{owners[0].last} ({street.split(',')[0] or number})"
            strangers.setdefault(_address(street) or number, (name, where, []))[2].append(number)
    found_gaps = [
        Gap(f"{owner.first} {owner.last}", PERSON, "crm", "custodian", where, tuple(numbers))
        for owner, where, numbers in unknown.values()
    ]
    book = BOOK in delivered
    for name, where, numbers in strangers.values():
        found_gaps.append(Gap(name, HOUSEHOLD, "crm", "custodian", where, tuple(numbers)))
        if book and not any(n in read.listed for n in numbers):
            found_gaps.append(Gap(name, HOUSEHOLD, BOOK, "custodian", where, tuple(numbers)))
    for household, numbers in households.items():
        if book and not any(n in read.listed for n in numbers):
            member = next(c for c in contacts if c.household == household)
            name = f"{member.household_name or household} ({household})"
            found_gaps.append(Gap(name, HOUSEHOLD, BOOK, "crm", member.where, tuple(numbers)))
    return found_gaps
