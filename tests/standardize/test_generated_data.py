"""Every variant the generator writes converts to the true value, or is flagged."""

import csv
import json
import random
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from onboardkit.datagen.config import resolve_config
from onboardkit.datagen.mess.formats import STATES, SUBTYPES, make_variant
from onboardkit.datagen.pipeline import DatasetResult, generate_dataset
from onboardkit.standardize.amounts import parse_money
from onboardkit.standardize.categories import category
from onboardkit.standardize.contact import address_line, phone, state
from onboardkit.standardize.dates import parse_date
from onboardkit.standardize.identifiers import account_number, account_shape
from onboardkit.standardize.names import clean_name, full_name
from onboardkit.standardize.result import Result

REFERENCE = date(2025, 12, 31)


def values(rng: random.Random) -> list[tuple[str, str, Any]]:
    """(kind, concept, true value) for many values of each kind the mess changes."""
    days = [date.fromordinal(rng.randrange(710_000, REFERENCE.toordinal())) for _ in range(400)]
    money = [Decimal(rng.randrange(1, 10**7) * step) for step in (1, 100) for _ in range(100)]
    return [
        *(("date", "account.open_date", d) for d in days),
        *(("money", "account.balance", m) for m in money),
        *(("account", "account.number", f"MC{rng.randrange(10**6):06d}") for _ in range(200)),
        *(("phone", "person.phone", f"(743) 555-{n:04d}") for n in range(100)),
        *(("state", "person.address_state", code) for code in STATES),
    ]


def convert(kind: str, text: str, shape: Any) -> Result[Any]:
    if kind == "date":
        return parse_date(text, REFERENCE)
    if kind == "money":
        return parse_money(text)
    if kind == "account":
        return account_number(text, shape)
    return phone(text) if kind == "phone" else state(text)


def test_every_format_variant_is_read_or_flagged() -> None:
    rng = random.Random(7)
    shape = account_shape(["MC100000"])
    seen = set()
    for kind, concept, true in values(rng):
        for subtype in SUBTYPES[kind]:
            variant = make_variant(subtype, true, "custodian", concept, rng)
            if variant is None:
                continue
            seen.add(subtype)
            result = convert(kind, variant.text, shape)
            assert result.value == true or result.flags, (subtype, true, variant.text, result)
            if subtype == "date_day_month_swap":
                assert "ambiguous_date" in result.flags, variant.text
    assert seen == {subtype for options in SUBTYPES.values() for subtype in options}


def rows(path: Path, first_header: str) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        lines = list(csv.reader(handle))
    start = next(i for i, line in enumerate(lines) if first_header in line)
    header = lines[start]
    return [
        dict(zip(header, line, strict=True))
        for line in lines[start + 1 :]
        if len(line) == len(header)
    ]


@pytest.mark.parametrize("preset", ["clean", "typical", "nightmare"])
def test_every_code_and_address_in_the_exports_is_understood(tmp_path: Path, preset: str) -> None:
    dataset = generate_dataset(resolve_config(preset, "sample", 5), tmp_path)
    exports = dataset.path / "exports"
    for row in rows(exports / "custodian" / "custodian_accounts.csv", "Acct #"):
        assert category("account_type", row["Acct Type"]).value, row
        assert category("account_status", row["Status"]).value, row
        assert address_line(row["Mail Addr"]).value, row
    for row in rows(exports / "custodian" / "custodian_positions.csv", "Acct #"):
        assert category("asset_class", row["Asset Class"]).value, row
    for row in rows(exports / "crm" / "crm_contacts.csv", "contact_id"):
        # Empty where the households mess removed it; that is not an unknown code.
        assert not category("household_role", row["household_role"]).flags, row
    for row in rows(exports / "crm" / "crm_linked_accounts.csv", "contact_id"):
        assert category("account_type", row["account_type"]).value, row


def test_custodian_owner_names_match_the_truth(clean_dataset: DatasetResult) -> None:
    firm = json.loads((clean_dataset.path / "truth" / "firm.json").read_text(encoding="utf-8"))
    people = {p["person_id"]: p for p in firm["people"]}
    owners = {a["account_number"]: a["owner_ids"] for a in firm["accounts"]}
    path = clean_dataset.path / "exports" / "custodian" / "custodian_accounts.csv"
    checked = 0
    for row in rows(path, "Acct #"):
        for text, person_id in zip(
            (row["Owner 1"], row["Owner 2"]), owners[row["Acct #"]], strict=False
        ):
            person = people[person_id]
            result = full_name(text)
            assert result.value, text
            true = (person["first_name"], person["last_name"], person["suffix"])
            read = (result.value.first, result.value.last, result.value.suffix)
            assert read == true or "recased" in result.flags, (text, true, result)
            checked += 1
    assert checked


def test_case_and_whitespace_variants_give_the_true_name(tmp_path: Path) -> None:
    dataset = generate_dataset(resolve_config("nightmare", "default", 42), tmp_path)
    lines = (dataset.path / "truth" / "mess_events.jsonl").read_text(encoding="utf-8").splitlines()
    checked = 0
    for event in map(json.loads, lines):
        if event.get("subtype") not in ("case_change", "whitespace_punct"):
            continue
        if event["concept"] not in ("person.first_name", "person.last_name"):
            continue
        result = clean_name(event["after"])
        assert result.value == event["before"] or result.flags, event
        checked += 1
    assert checked
