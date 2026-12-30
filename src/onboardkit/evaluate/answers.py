"""The parts of a dataset's answer key that the checks need."""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from onboardkit.datagen.answer_keys.writer import read_table
from onboardkit.ingest.files import SubmissionError

# The kind of thing each identifying column names, by what the column means: an unfamiliar export
# gives it another header.
KEY_KINDS = {
    "person.source_id": "client",
    "household.source_id": "household",
    "account.number": "account",
    "holding.account_number": "account",
    "holding.security_symbol": "security",
}
ARCHIVE_TABLE = "archive"  # rows the pipeline is meant to ignore
STALE = "stale:"  # an account a source lists that the firm no longer holds there

Place = tuple[str, str, int]  # file, sheet (empty for a CSV file), row number


@dataclass(frozen=True)
class Row:
    """One exported row, and the true things it stands for by kind."""

    source: str
    archived: bool
    stands_for: dict[str, frozenset[str]]
    uid: str
    people: tuple[str, ...]  # in the order the source lists them
    household: str
    account: str  # empty for a stale listing and for a position
    holding: str
    stale: bool


@dataclass(frozen=True)
class AnswerKey:
    exports: dict[str, str]  # path under exports/ to sha256
    rows: dict[Place, Row]
    keys: dict[tuple[str, str, str], frozenset[str]]  # source, kind, key as written
    owners: dict[str, frozenset[str]]  # account to the people who own it


def _digest(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def _key_columns(truth: Path) -> dict[tuple[str, str, str], str]:
    """(file, sheet, header) of each identifying column, to the kind of thing it names."""
    return {
        (row["file"], row["sheet"], row["header"]): KEY_KINDS[row["concept"]]
        for row in read_table(truth / "column_mappings.csv")
        if row["concept"] in KEY_KINDS
    }


def _keys_of(
    record: dict[str, str], kinds: dict[tuple[str, str, str], str]
) -> list[tuple[str, str]]:
    """The kind and text of each identifying cell of a provenance record."""
    pairs = []
    for part in record["source_keys"].split("|"):
        column, _, text = part.partition("=")
        if kind := kinds.get((record["file"], record["sheet"], column)):
            pairs.append((kind, text.strip()))
    return pairs


def read_answer_key(dataset: Path) -> AnswerKey:
    """Read ``truth/`` and checksum ``exports/`` of one generated dataset."""
    truth, exports = dataset / "truth", dataset / "exports"
    if not (truth / "provenance.csv").is_file() or not exports.is_dir():
        raise SubmissionError(f"{dataset} is not a generated dataset with exports/ and truth/")
    firm = json.loads((truth / "firm.json").read_text(encoding="utf-8"))
    account_of = {h["holding_id"]: h["account_id"] for h in firm["holdings"]}
    owners = {a["account_id"]: frozenset(a["owner_ids"]) for a in firm["accounts"]}

    key_columns = _key_columns(truth)
    rows: dict[Place, Row] = {}
    keys: defaultdict[tuple[str, str, str], set[str]] = defaultdict(set)
    for record in read_table(truth / "provenance.csv"):
        named = _keys_of(record, key_columns)
        account = record["account_id"] or account_of.get(record["holding_id"], "")
        if not account:
            account = next((STALE + text for kind, text in named if kind == "account"), "")
        things = {
            "client": record["person_ids"].split("|"),
            "household": [record["household_id"]],
            "account": [account],
            "security": [record["security_id"]],
        }
        row = Row(
            record["source"],
            record["table"] == ARCHIVE_TABLE,
            {kind: frozenset(filter(None, found)) for kind, found in things.items()},
            record["row_uid"],
            tuple(filter(None, record["person_ids"].split("|"))),
            record["household_id"],
            record["account_id"],
            record["holding_id"],
            record["origin"] == "stale_extra",
        )
        rows[record["file"], record["sheet"], int(record["row_number"])] = row
        for kind, text in named:
            # A linked account row names one person; a custodian row can stand for two.
            keys[record["source"], kind, text] |= row.stands_for[kind]
    return AnswerKey(
        {p.relative_to(exports).as_posix(): _digest(p) for p in exports.rglob("*") if p.is_file()},
        rows,
        {key: frozenset(found) for key, found in keys.items()},
        owners,
    )
