"""What the answer key says each exported cell should read, and what its source says instead.

Values are in the form the standardize step stores them: text, decimals as text, ISO dates, and
the parts of a name or an address.
"""

from __future__ import annotations

import json
from collections import defaultdict
from decimal import Decimal
from pathlib import Path
from typing import Any

from onboardkit.datagen.answer_keys.writer import read_table
from onboardkit.datagen.rng import derive_rng
from onboardkit.datagen.sources.book_of_business import household_label, stale_balance
from onboardkit.datagen.truth.model import (
    TruthAccount,
    TruthHolding,
    TruthHousehold,
    TruthPerson,
    TruthSecurity,
)
from onboardkit.evaluate.answers import Row

BOOK, CUSTODIAN = "book_of_business", "custodian"
# The book of business writes IRA for both of these.
PLAIN_IRA = ("traditional_ira", "rollover_ira")
# Columns that hold no fact of the model.
NOT_FACTS = ("meta.notes", "meta.review_date", "holding.price")
# Entity names in source_id_map.csv for the sources' own ids.
SOURCE_IDS = {"person.source_id": "person", "household.source_id": "household"}


class Expected:
    """The truth firm and the recorded changes of one dataset."""

    def __init__(self, dataset: Path) -> None:
        truth = dataset / "truth"
        firm = json.loads((truth / "firm.json").read_text(encoding="utf-8"))
        self.as_of = firm["as_of_date"]
        self.seed = firm["root_seed"]
        manifest = json.loads((dataset / "manifest.json").read_text(encoding="utf-8"))
        self.book = manifest["config"]["book_of_business"]
        self.people = {p["person_id"]: TruthPerson.model_validate(p) for p in firm["people"]}
        self.households = {
            h["household_id"]: TruthHousehold.model_validate(h) for h in firm["households"]
        }
        self.accounts = {a["account_id"]: TruthAccount.model_validate(a) for a in firm["accounts"]}
        self.securities = {
            s["security_id"]: TruthSecurity.model_validate(s) for s in firm["securities"]
        }
        self.holdings = {h["holding_id"]: TruthHolding.model_validate(h) for h in firm["holdings"]}
        # (file, sheet, header) to the fact the column holds, and which owner for an owner column.
        self.columns = {
            (r["file"], r["sheet"], r["header"]): (r["concept"], int(r["slice"] or 0))
            for r in read_table(truth / "column_mappings.csv")
        }
        self.ids: defaultdict[tuple[str, str, str], set[str]] = defaultdict(set)
        for r in read_table(truth / "source_id_map.csv"):
            self.ids[r["source"], r["entity_type"], r["truth_id"]].add(r["source_id"].upper())
        self._changes(truth)

    def _changes(self, truth: Path) -> None:
        # (row uid, concept) to what the source was made to say.
        self.said: defaultdict[tuple[str, str], list[str]] = defaultdict(list)
        self.rehoused: set[str] = set()  # rows whose household was split or duplicated
        lines = (truth / "mess_events.jsonl").read_text(encoding="utf-8").splitlines()
        for event in map(json.loads, lines):
            if event["effect"] == "format_variant":
                continue  # the same thing written another way: reading it is the pipeline's job
            for uid in event["row_uids"]:
                if event["subtype"] in ("split", "duplicate"):
                    self.rehoused.add(uid)
                elif event["subtype"] == "stale_value":
                    self.said[uid, "account.balance"].append(event["after"])
                    prior = event["detail"].rpartition("prior_as_of=")[2]
                    self.said[uid, "account.balance_as_of"].append(prior)
                elif event["concept"] and event["after"] is not None:
                    self.said[uid, event["concept"]].append(event["after"])

    def book_balance(self, account_id: str) -> str:
        """The book's own rounded and stale figure, before any mess.

        It is worked out again as the generator did: ``discrepancies.csv`` records it only when
        another source states the account too.
        """
        amount = stale_balance(
            self.accounts[account_id].balance,
            self.book["inherent_drift"],
            Decimal(str(self.book["round_to"])),
            derive_rng(self.seed, BOOK, account_id),
        )
        return str(amount)

    def truth(self, concept: str, owner: int, row: Row) -> list[Any]:
        """Every way the truth may read in this cell; empty when it says nothing."""
        if kind := SOURCE_IDS.get(concept):
            things = row.people if kind == "person" else (row.household,)
            return sorted(
                set().union(*(self.ids.get((row.source, kind, x), set()) for x in things))
            )
        if concept == "account.owner_names":
            if owner >= len(row.people):
                return []
            person = self.people[row.people[owner]]
            return [
                {
                    "first": person.first_name,
                    "middle": person.middle_initial,
                    "last": person.last_name,
                    "suffix": person.suffix,
                }
            ]
        return [value for value in self._facts(concept, row) if value is not None]

    def _facts(self, concept: str, row: Row) -> list[Any]:
        if concept.startswith("person.") and row.people:
            return [self._person(concept, row)]
        if concept.startswith("household.") and row.household:
            household = self.households[row.household]
            if concept == "household.advisor":
                return [household.advisor]
            if row.source == BOOK:
                return [household_label(household, [self.people[m] for m in household.member_ids])]
            return [household.display_name]
        if concept.startswith("holding.") and row.holding:
            return [self._holding(concept, self.holdings[row.holding])]
        if concept.startswith("account.") and row.account:
            return self._account(concept, self.accounts[row.account], row.source)
        return []

    def _person(self, concept: str, row: Row) -> Any:
        person = self.people[row.people[0]]  # the first owner of an account row
        fact = concept.removeprefix("person.")
        if fact == "household_role":
            return person.household_role.value
        if fact == "client_since":
            return self.households[person.household_id].client_since.isoformat()
        if fact == "date_of_birth":
            return person.date_of_birth.isoformat()
        if fact == "phone" and person.phone:
            digits = "".join(c for c in person.phone if c.isdigit())[-10:]
            return f"({digits[:3]}) {digits[3:6]}-{digits[6:]}"
        if fact == "address_line1" and row.source == CUSTODIAN:  # the whole mailing address
            return {
                "street": person.address_line1,
                "city": person.address_city,
                "state": person.address_state,
                "postal_code": person.address_postal,
            }
        return getattr(person, fact)

    def _holding(self, concept: str, holding: TruthHolding) -> Any:
        security = self.securities[holding.security_id]
        return {
            "holding.account_number": self.accounts[holding.account_id].account_number,
            "holding.security_symbol": security.symbol,
            "holding.security_name": security.name,
            "holding.asset_class": security.asset_class.value,
            "holding.quantity": holding.quantity,
            "holding.value": holding.value,
            "holding.as_of": self.as_of,
        }[concept]

    def _account(self, concept: str, account: TruthAccount, source: str) -> list[Any]:
        if concept == "account.type":
            kind = account.account_type.value
            return [kind, "ira"] if source == BOOK and kind in PLAIN_IRA else [kind]
        return [
            {
                "account.number": account.account_number,
                "account.registration": account.registration_title,
                "account.status": account.status.value,
                "account.open_date": account.open_date.isoformat(),
                "account.balance": account.balance,
                "account.balance_as_of": account.balance_as_of.isoformat(),
            }[concept]
        ]

    def source_says(self, concept: str, row: Row, original: str) -> list[str]:
        """What the generator had this source say here instead of the truth."""
        said = list(self.said.get((row.uid, concept), ()))
        if concept == "account.type" and row.source == BOOK:
            said += ["ira" for kind in said if kind in PLAIN_IRA]
        if concept == "account.balance" and row.source == BOOK and row.account:
            said.append(self.book_balance(row.account))
        # A split or duplicated household is renamed, and the key does not record the new name.
        if row.uid in self.rehoused and concept in ("household.name", "person.household_role"):
            said.append(original)
        return said


def loose(value: Any) -> str:
    """Text without the differences that tidying removes: case, full stops and spacing."""
    if isinstance(value, dict):
        value = " ".join(str(part) for part in value.values() if part)
    return " ".join(str(value).replace(".", " ").split()).casefold()


def matches(read: Any, truth: Any, fold: bool) -> bool:
    """Whether a stored value reads as a truth value; ``fold`` ignores case."""
    if read is None:
        return False
    if isinstance(truth, Decimal):
        return Decimal(read) == truth
    if isinstance(truth, dict):
        return all(
            matches(read[part], wanted, fold) if wanted is not None else not read[part]
            for part, wanted in truth.items()
        )
    return bool(read.casefold() == truth.casefold() if fold else read == truth)


def reads_as_said(read: Any, said: str, concept: str) -> bool:
    if read is None:
        return False
    if concept == "account.balance":
        return Decimal(read) == Decimal(said)
    if isinstance(read, dict):
        # The stored parts, in the order a name is written.
        read = " ".join(str(read[p]) for p in ("first", "middle", "last", "suffix") if read.get(p))
    return loose(read) == loose(said)
