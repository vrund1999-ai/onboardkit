"""Compare the exceptions found with the discrepancies the dataset holds (E32-S3).

A pair here is an account and either a source that lacks it, a fact and a source that states
it differently, or a book that alone still lists it; or a person or household and a source that
lacks them. The key names those by its own ids, so what was reported is turned into them by the
accounts that showed it.
"""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sqlalchemy import Engine

from onboardkit.datagen.answer_keys.writer import read_table
from onboardkit.evaluate.answers import read_answer_key
from onboardkit.evaluate.check import require_exports_of
from onboardkit.ingest.submit import find_firm
from onboardkit.matching.names import Like
from onboardkit.matching.names import compare as compare_names
from onboardkit.reconcile.find import COMPARED, MISSING, STALE, Finding, find, latest_built

KINDS = ("missing", "stale", *COMPARED, "person", "household")
NO_LINK = "crm=no link for "

Item = tuple[str, str, str]  # account number, field (empty unless it differs), source


@dataclass(frozen=True)
class Kind:
    name: str
    expected: int
    found: int  # of those expected
    missed: tuple[Item, ...]
    extra: tuple[Item, ...]  # reported, and not in the answer key


@dataclass(frozen=True)
class ExceptionScores:
    kinds: tuple[Kind, ...]
    not_looked_for: int  # entries of the key about something else


def expected_items(truth: Path) -> tuple[dict[str, set[Item]], int]:
    """What the key says should be found, by kind, and how many of its entries are of no kind."""
    firm = json.loads((truth / "firm.json").read_text(encoding="utf-8"))
    number = {a["account_id"]: a["account_number"] for a in firm["accounts"]}
    owners = {a["account_id"]: len(a["owner_ids"]) for a in firm["accounts"]}
    wanted: dict[str, set[Item]] = {kind: set() for kind in KINDS}
    other = 0
    unlinked: Counter[str] = Counter()
    for row in read_table(truth / "discrepancies.csv"):
        field = row["concept"].removeprefix("account.")
        others = row["other_values"].split("|")
        if row["kind"] == "missing_in_source" and row["entity_type"] == "account":
            # A missing link for one of several owners is not the account missing from the CRM.
            if others[0].startswith(NO_LINK) and owners[row["truth_id"]] > 1:
                unlinked[row["truth_id"]] += 1
            else:
                wanted["missing"].add((number[row["truth_id"]], "", row["sources"]))
        elif row["kind"] == "value_conflict" and field in COMPARED:
            account = number[row["truth_id"]]
            wanted[field].update((account, field, v.split("=", 1)[0]) for v in others)
        elif row["kind"] == "stale_extra":
            wanted["stale"].add((others[0].split("=", 1)[1], "", row["sources"]))
        elif row["kind"] == "missing_in_source" and row["entity_type"] in ("person", "household"):
            kind = row["entity_type"]
            wanted[kind].add((row["truth_id"], kind, row["sources"]))
        else:
            other += 1
    for account, count in unlinked.items():
        if count < owners[account]:
            wanted["ownership"].add((number[account], "ownership", "crm"))
        else:  # no owner is linked at all
            wanted["missing"].add((number[account], "", "crm"))
    return wanted, other


def truth_item(finding: Finding, firm: dict[str, Any]) -> Item:
    """A reported person or household under the answer key's id, or by name when it has none."""
    accounts = [a for a in firm["accounts"] if a["account_number"] in finding.accounts]
    if finding.field == "household":
        ids = {a["household_id"] for a in accounts}
    else:
        owners = {owner for a in accounts for owner in a["owner_ids"]}
        first, _, last = finding.account_number.partition(" ")
        ids = {
            p["person_id"]
            for p in firm["people"]
            if p["person_id"] in owners
            and compare_names(first, p["first_name"]) != Like.DIFFERENT
            and compare_names(last, p["last_name"]) != Like.DIFFERENT
        }
    name = min(ids) if ids else finding.account_number
    return (name, finding.field, finding.source)


def score_exceptions(engine: Engine, firm: str, dataset: Path) -> ExceptionScores:
    answers = read_answer_key(dataset)
    with engine.connect() as connection:
        firm_id = find_firm(connection, firm)
        submission = latest_built(connection, firm_id, firm)
        require_exports_of(connection, firm_id, submission, answers, dataset)
    wanted, other = expected_items(dataset / "truth")
    reported: dict[str, set[Item]] = {kind: set() for kind in KINDS}
    facts = json.loads((dataset / "truth" / "firm.json").read_text(encoding="utf-8"))
    for finding in find(engine, firm):
        kind = finding.field or {MISSING: "missing", STALE: "stale"}[finding.kind]
        if kind in ("person", "household"):
            reported[kind].add(truth_item(finding, facts))
        else:
            reported[kind].add((finding.account_number, finding.field, finding.source))
    return ExceptionScores(
        tuple(
            Kind(
                kind,
                len(wanted[kind]),
                len(wanted[kind] & reported[kind]),
                tuple(sorted(wanted[kind] - reported[kind])),
                tuple(sorted(reported[kind] - wanted[kind])),
            )
            for kind in KINDS
        ),
        other,
    )
