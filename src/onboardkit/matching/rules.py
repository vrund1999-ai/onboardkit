"""Compare mentions by rules and keep the evidence (E20-S2).

Only mentions that share something are compared. Every comparison gives a verdict from a named
rule, the confidence of that rule, and the facts for and against. Nothing here asks the AI
service or changes the model.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from functools import lru_cache
from itertools import combinations
from pathlib import Path
from typing import Literal

import yaml

from onboardkit.matching.mentions import Mention
from onboardkit.matching.names import Like, compare, plain

RULES_PATH = Path(__file__).with_name("rules.yaml")

Verdict = Literal["match", "uncertain", "different"]
Key = tuple[int, str]  # a mention: its source record and slot


@dataclass(frozen=True)
class Evidence:
    fact: str
    finding: str  # "same", "different", "shared", "swapped", "initial", "near", "together"
    supports: bool
    strong: bool = False  # strong evidence against keeps a pair apart whatever else agrees


@dataclass(frozen=True)
class Candidate:
    kind: Literal["person", "household"]
    left: Key
    right: Key
    rule: str
    verdict: Verdict
    confidence: float
    evidence: tuple[Evidence, ...]

    @property
    def conflicting(self) -> bool:
        return any(e.strong and not e.supports for e in self.evidence)


@lru_cache(maxsize=1)
def table() -> dict[str, dict[str, tuple[Verdict, float]]]:
    loaded = yaml.safe_load(RULES_PATH.read_text(encoding="utf-8"))
    return {
        kind: {name: (rule["verdict"], rule["confidence"]) for name, rule in rules.items()}
        for kind, rules in loaded.items()
    }


def key(mention: Mention) -> Key:
    return mention.record_id, mention.slot


def _value(mention: Mention, fact: str, own_only: bool = False) -> str:
    found = mention.facts.get(fact)
    return "" if found is None or (own_only and found.shared) else found.value


def _accounts(mention: Mention) -> set[str]:
    return {account.value for account in mention.accounts}


def _address(mention: Mention) -> str:
    street = plain(_value(mention, "street"))
    return f"{street} {_value(mention, 'postal_code')[:5]}" if street else ""


def _name_key(mention: Mention) -> tuple[str, str]:
    return plain(_value(mention, "first_name")), plain(_value(mention, "last_name"))


@dataclass(frozen=True)
class Context:
    """What is known from the rows as a whole."""

    together: frozenset[frozenset[tuple[str, str]]]  # names written side by side on one row
    households: Mapping[int, frozenset[str]]  # source record to the households its row is of


def names_together(people: Iterable[Mention]) -> frozenset[frozenset[tuple[str, str]]]:
    by_row: dict[int, list[tuple[str, str]]] = defaultdict(list)
    for mention in people:
        by_row[mention.record_id].append(_name_key(mention))
    return frozenset(
        frozenset(pair)
        for names in by_row.values()
        for pair in combinations(names, 2)
        if pair[0] != pair[1]
    )


def _agreement(fact: str, left: str, right: str, strong: bool = False) -> Evidence | None:
    if not left or not right:
        return None
    same = left.casefold() == right.casefold()
    return Evidence(fact, "same" if same else "different", same, strong and not same)


def _person_evidence(
    left: Mention, right: Mention, context: Context
) -> tuple[Like, Like, bool, list[Evidence]]:
    """(first name, last name, names swapped, evidence)."""
    first_a, last_a = _value(left, "first_name"), _value(left, "last_name")
    first_b, last_b = _value(right, "first_name"), _value(right, "last_name")
    first, last = compare(first_a, first_b), compare(last_a, last_b)
    swapped = (first, last) != (Like.SAME, Like.SAME) and (
        compare(first_a, last_b),
        compare(last_a, first_b),
    ) == (Like.SAME, Like.SAME)
    found: list[Evidence] = []
    if swapped:
        found.append(Evidence("name", "swapped", True))
    else:
        found.append(Evidence("first_name", first, first is not Like.DIFFERENT))
        found.append(Evidence("last_name", last, last is not Like.DIFFERENT))
    if frozenset((_name_key(left), _name_key(right))) in context.together:
        found.append(Evidence("name", "together", False, strong=True))
    optional = [
        _agreement("suffix", _value(left, "suffix"), _value(right, "suffix"), strong=True),
        _agreement(
            "date_of_birth",
            _value(left, "date_of_birth"),
            _value(right, "date_of_birth"),
            strong=True,
        ),
        _agreement(
            "tax_id",
            _value(left, "tax_id_last4", own_only=True),
            _value(right, "tax_id_last4", own_only=True),
            strong=True,
        ),
        _agreement("email", _value(left, "email"), _value(right, "email")),
        _agreement("phone", _value(left, "phone"), _value(right, "phone")),
        _agreement("address", _address(left), _address(right)),
    ]
    found += [e for e in optional if e]
    if _accounts(left) & _accounts(right):
        found.append(Evidence("account", "shared", True))
    homes = context.households
    if homes.get(left.record_id, frozenset()) & homes.get(right.record_id, frozenset()):
        found.append(Evidence("household", "shared", True))
    return first, last, swapped, found


def _person_rule(first: Like, last: Like, swapped: bool, evidence: list[Evidence]) -> str:
    if any(e.strong and not e.supports for e in evidence):
        return "strong_conflict"
    agreed = {e.fact for e in evidence if e.supports and e.finding in ("same", "shared")}
    identifier = agreed & {"account", "email", "phone", "date_of_birth", "tax_id"}
    near_fact = identifier or agreed & {"address", "household"}
    if swapped:
        return "swapped_name_and_fact" if near_fact else "nothing_in_favor"
    if (first, last) == (Like.SAME, Like.SAME):
        if identifier:
            return "name_and_identifier"
        if "address" in agreed:
            return "name_and_address"
        return "name_and_household" if "household" in agreed else "name_alone"
    if not near_fact and (first, last) == (Like.SAME, Like.NEAR):
        return "near_name_alone"  # for judgment (E21): a double surname or a slip
    if not near_fact or Like.DIFFERENT is last:
        # A surname that changed altogether is left to judgment only when the first name holds.
        kept = first is Like.SAME and near_fact
        return "near_name_and_fact" if kept else "nothing_in_favor"
    if first is Like.DIFFERENT:
        return "other_first_name_and_fact"
    return "initial_and_fact" if Like.INITIAL in (first, last) else "near_name_and_fact"


def compare_people(left: Mention, right: Mention, context: Context) -> Candidate:
    first, last, swapped, evidence = _person_evidence(left, right, context)
    rule = _person_rule(first, last, swapped, evidence)
    verdict, confidence = table()["person"][rule]
    return Candidate("person", key(left), key(right), rule, verdict, confidence, tuple(evidence))


@dataclass(frozen=True)
class Home:
    """A household mention with what its row says about the people in it."""

    mention: Mention
    members: frozenset[int]  # the person groups named on its row
    addresses: frozenset[str]


def compare_homes(left: Home, right: Home) -> Candidate:
    a, b = left.mention, right.mention
    evidence: list[Evidence] = []
    for fact in ("household_key", "name", "advisor"):
        if found := _agreement(fact, _value(a, fact), _value(b, fact)):
            evidence.append(found)
    for fact, shared in (
        ("account", _accounts(a) & _accounts(b)),
        ("member", left.members & right.members),
        ("address", left.addresses & right.addresses),
    ):
        if shared:
            evidence.append(Evidence(fact, "shared", True))
    agreed = {e.fact for e in evidence if e.supports}
    if "household_key" in agreed:
        rule = "same_key"
    elif "account" in agreed:
        rule = "account_and_member" if "member" in agreed else "account"
    elif {"member", "name"} <= agreed:
        rule = "member_and_name"
    elif {"name", "address"} <= agreed:
        rule = "name_and_address"
    elif agreed & {"member", "address"}:
        rule = "member_or_address"
    else:
        rule = "name_alone" if "name" in agreed else "nothing_in_favor"
    verdict, confidence = table()["household"][rule]
    return Candidate("household", key(a), key(b), rule, verdict, confidence, tuple(evidence))


def pairs_sharing(mentions: Mapping[Key, set[str]]) -> list[tuple[Key, Key]]:
    """Every pair of mentions with a value in common, once, in a set order."""
    blocks: dict[str, list[Key]] = defaultdict(list)
    for mention_key in sorted(mentions):
        for value in mentions[mention_key]:
            blocks[value].append(mention_key)
    return sorted({pair for block in blocks.values() for pair in combinations(block, 2)})


def shared_things(mention: Mention) -> set[str]:
    """What makes a mention worth comparing with another that has it too."""
    words = [_value(mention, "first_name"), _value(mention, "last_name")]
    words += _value(mention, "last_name").split("-")
    if mention.kind == "household":
        words = [_value(mention, "name"), _value(mention, "household_key")]
    found = {f"name:{plain(word)}" for word in words if plain(word)}
    found |= {f"account:{number}" for number in _accounts(mention)}
    for fact in ("email", "phone"):
        if value := _value(mention, fact):
            found.add(f"{fact}:{value.casefold()}")
    if address := _address(mention):
        found.add(f"address:{address}")
    return found
