"""Two firms in one database, seen through every command that shows their data (E14-S3)."""

import re
import shutil
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import Any

import pytest
import typer
from sqlalchemy import Connection, select
from typer.testing import CliRunner

from onboardkit.cli import app
from onboardkit.datagen.config import resolve_config
from onboardkit.datagen.pipeline import generate_dataset
from onboardkit.db import migrate
from onboardkit.db.engine import make_engine
from onboardkit.model import tables as t

runner = CliRunner()
FIRST, SECOND = "First Example", "Second Example"
AS_OF = "2025-12-31"
# Enough for every kind of file and flag, and much quicker than the sample size.
HOUSEHOLDS = 5
# Commands that show no firm's data.
NO_FIRM_DATA = {("db", "upgrade"), ("db", "current"), ("ai", "check"), ("serve",), ("screen",)}

Snapshot = dict[str, list[str]]


def command_names(command: Any, path: tuple[str, ...] = ()) -> set[tuple[str, ...]]:
    """Every command the command line offers, such as ("trace", "row")."""
    below = getattr(command, "commands", None)
    if below is None:
        return {path}
    return set().union(*(command_names(c, (*path, name)) for name, c in below.items()))


class Cli:
    """Run commands and remember which of them were run."""

    def __init__(self) -> None:
        self.ran: set[tuple[str, ...]] = set()
        self.known = command_names(typer.main.get_command(app))

    def __call__(self, *arguments: str, code: int = 0) -> str:
        result = runner.invoke(app, list(arguments))
        assert result.exit_code == code, (arguments, result.output)
        self.ran |= {name for name in self.known if arguments[: len(name)] == name}
        return result.output


@pytest.fixture
def url(test_database_url: str, monkeypatch: pytest.MonkeyPatch) -> Iterator[str]:
    monkeypatch.setenv("ONBOARDKIT_DATABASE_URL", test_database_url)
    migrate.upgrade(test_database_url)
    try:
        yield test_database_url
    finally:
        migrate.downgrade(test_database_url)


def query(url: str, action: Any) -> Any:
    engine = make_engine(url)
    try:
        with engine.connect() as connection:
            return action(connection)
    finally:
        engine.dispose()


def firm_id(connection: Connection, firm: str) -> int:
    return connection.execute(select(t.firm.c.id).where(t.firm.c.name == firm)).scalar_one()


def every_stored_row(url: str, firm: str) -> Snapshot:
    """All of a firm's rows in every table."""

    def read(connection: Connection) -> Snapshot:
        own = firm_id(connection, firm)
        stored = {}
        for table in t.metadata.sorted_tables:
            key = table.c.id if table is t.firm else table.c.firm_id
            found = connection.execute(select(table).where(key == own))
            stored[table.name] = sorted(repr(tuple(row)) for row in found)
        return stored

    return query(url, read)


def submissions(url: str, firm: str) -> list[int]:
    def read(connection: Connection) -> list[int]:
        s = t.submission.c
        ordered = select(s.id).where(s.firm_id == firm_id(connection, firm)).order_by(s.id)
        return list(connection.execute(ordered).scalars())

    return query(url, read)


def keys(url: str, firm: str) -> dict[str, set[str]]:
    """What the firm's sources call its accounts, clients, households and securities."""

    def read(connection: Connection) -> dict[str, set[str]]:
        own = firm_id(connection, firm)
        a = t.alias.c
        named = {
            "account": select(t.account.c.account_number).where(t.account.c.firm_id == own),
            "client": select(a.source_key).where(a.firm_id == own, a.client_id.is_not(None)),
            "household": select(a.source_key).where(a.firm_id == own, a.household_id.is_not(None)),
            "security": select(t.security.c.identifier).where(t.security.c.firm_id == own),
        }
        return {
            kind: {key for key in connection.execute(found).scalars() if key}
            for kind, found in named.items()
        }

    return query(url, read)


def rows_to_trace(url: str, firm: str, submission: int) -> list[tuple[str, str | None, int]]:
    """The first and last data row of every file and sheet of a submission."""

    def read(connection: Connection) -> list[tuple[str, str | None, int]]:
        r, f = t.source_record.c, t.submission_file.c
        found = connection.execute(
            select(r.file, r.sheet, r.row_number)
            .join_from(t.source_record, t.submission_file, f.id == r.submission_file_id)
            .where(f.submission_id == submission, r.role == "data")
            .order_by(r.file, r.sheet, r.row_number)
        )
        ends: dict[tuple[str, str | None], list[int]] = {}
        for file, sheet, number in found:
            ends.setdefault((file, sheet), []).append(number)
        return [
            (file, sheet, number)
            for (file, sheet), numbers in ends.items()
            for number in (numbers[0], numbers[-1])
        ]

    return query(url, read)


def load(cli: Cli, url: str, firm: str, exports: Path) -> str:
    """Submit, standardize and match a folder, returning what the commands printed."""
    printed = cli("ingest", str(exports), "--firm", firm)
    number = str(submissions(url, firm)[-1])
    printed += cli("standardize", number, "--firm", firm, "--as-of", AS_OF, "--show-flags")
    printed += cli("match", number, "--firm", firm)
    return numbered(url, firm, printed)


def numbered(url: str, firm: str, printed: str) -> str:
    """Count the firm's submissions from 1, so runs beside another firm compare with runs alone."""
    own = {number: place for place, number in enumerate(submissions(url, firm), 1)}
    printed = re.sub(r"(?m)^  #\d+ ", "  #n ", printed)  # candidate numbers span the firms
    return re.sub(r"submission (\d+)", lambda m: f"submission #{own[int(m[1])]}", printed)


def everything_shown(
    cli: Cli, url: str, firm: str, exports: Path, asked: dict[str, list[str]]
) -> dict[str, str]:
    """The output of every command that reads the firm's data, by what was asked."""
    mine = submissions(url, firm)
    commands: list[Sequence[str]] = [("submissions", "list")]
    commands += [("submissions", "show", str(number)) for number in mine]
    commands.append(("ingest", str(exports)))  # already submitted: only reports
    commands.append(("report", str(mine[-1]), "--rows"))
    commands.append(("score", str(mine[-1]), str(exports.parent)))
    commands.append(("matches",))
    commands.append(("merge", "waiting"))
    commands.append(("merge", "decisions"))
    commands.append(("settings", "show"))
    commands.append(("history",))
    commands.append(("review", "list"))
    commands.append(("reconcile", "show"))
    commands.append(("reconcile", "rules", "show"))
    commands.append(("reconcile", "health"))
    commands.append(("workbook", "write", "--out", str(exports.parent / "summary.xlsx")))
    commands.append(("workbook", "exceptions", "--out", str(exports.parent / "open.xlsx")))
    commands.append(("workbook", "changes", "--out", str(exports.parent / "changes.xlsx")))
    commands.append(("score-exceptions", str(exports.parent)))
    commands.append(("score-matches", str(exports.parent)))
    for kind, wanted in asked.items():
        commands += [("trace", "value", kind, key) for key in wanted]
    for file, sheet, row in rows_to_trace(url, firm, mine[-1]):
        extra = ("--sheet", sheet) if sheet else ()
        commands.append(("trace", "row", file, str(row), *extra))
    shown = {}
    for command in commands:
        parts = [
            part
            for part in command
            if part not in (str(exports), str(exports.parent)) and not part.endswith(".xlsx")
        ]
        for at in (2, 1):  # where "submissions show", "report" and "score" take a submission number
            if (
                parts[0] in (("report", "score") if at == 1 else ("submissions",))
                and len(parts) > at
            ):
                parts[at] = f"#{mine.index(int(parts[at])) + 1}"
        label = " ".join(parts)
        shown[label] = numbered(url, firm, cli(*command, "--firm", firm))
    return shown


@pytest.mark.db
@pytest.mark.slow
def test_nothing_of_one_firm_reaches_the_other(url: str, tmp_path: Path) -> None:
    cli = Cli()
    exports = {
        firm: generate_dataset(
            resolve_config("typical", HOUSEHOLDS, seed), tmp_path / str(seed)
        ).path
        / "exports"
        for firm, seed in ((FIRST, 9), (SECOND, 10))
    }

    # The second firm on its own, to know what it looks like with nothing beside it.
    loaded_alone = load(cli, url, SECOND, exports[SECOND])
    second_keys = keys(url, SECOND)
    asked_of_second = {kind: [min(found)] for kind, found in second_keys.items()}
    alone = everything_shown(cli, url, SECOND, exports[SECOND], asked_of_second)
    migrate.downgrade(url)
    migrate.upgrade(url)

    load(cli, url, FIRST, exports[FIRST])
    first_keys = keys(url, FIRST)
    # Ask each firm for keys that both use, where a mix-up would answer with the other's.
    shared = {kind: sorted(first_keys[kind] & second_keys[kind]) for kind in first_keys}
    assert shared["security"], "the two firms should hold some of the same securities"
    asked_of_first = {kind: [min(found)] for kind, found in first_keys.items()}
    for kind, both in shared.items():
        for key in both[:1]:
            asked_of_second[kind] = sorted({*asked_of_second[kind], key})
            asked_of_first[kind] = sorted({*asked_of_first[kind], key})
    first_shown = everything_shown(cli, url, FIRST, exports[FIRST], asked_of_first)
    first_stored = every_stored_row(url, FIRST)

    # The second firm beside the first: the same as on its own.
    assert load(cli, url, SECOND, exports[SECOND]) == loaded_alone
    beside = everything_shown(cli, url, SECOND, exports[SECOND], asked_of_second)
    assert {label: beside[label] for label in alone} == alone

    # Again, from a folder one contact shorter, which rebuilds the second firm's model.
    changed = tmp_path / "changed"
    shutil.copytree(exports[SECOND], changed)
    contacts = changed / "crm" / "crm_contacts.csv"
    contacts.write_bytes(b"".join(contacts.read_bytes().splitlines(keepends=True)[:-1]))
    second_before = every_stored_row(url, SECOND)
    load(cli, url, SECOND, changed)
    assert every_stored_row(url, SECOND) != second_before

    assert every_stored_row(url, FIRST) == first_stored
    assert everything_shown(cli, url, FIRST, exports[FIRST], asked_of_first) == first_shown

    # Asking one firm for what only the other has finds nothing.
    theirs = str(submissions(url, FIRST)[0])
    own_only = min(first_keys["account"] - second_keys["account"])
    contacts_file = "crm/crm_contacts.csv"
    mapping = tmp_path / "mapping.yaml"
    mapping.write_text(
        f"file: {contacts_file}\nlayout: crm_contacts\ncolumns: {{contact_id: contact_id}}\n",
        encoding="utf-8",
    )
    for command in (
        ("submissions", "show", theirs),
        ("standardize", theirs),
        ("report", theirs),
        ("score", theirs, str(exports[FIRST].parent)),
        ("match", theirs),
        ("matches", "--submission", theirs),
        ("score-matches", str(exports[FIRST].parent), "--submission", theirs),
        ("trace", "row", contacts_file, "2", "--submission", theirs),
        ("trace", "value", "account", own_only),
        ("judge", "--submission", theirs),
        ("merge", "waiting", "--submission", theirs),
        ("merge", "decisions", "--submission", theirs),
        ("merge", "same", "a:2:contact", "b:2:contact", "--submission", theirs),
        ("merge", "different", "a:2:contact", "b:2:contact", "--submission", theirs),
        ("merge", "approve", "1"),
        ("merge", "apply", "--submission", theirs),
        ("merge", "reject", "1"),
        ("mapping", "show", theirs),
        ("mapping", "suggest", theirs),
        ("mapping", "set", theirs, str(mapping)),
        ("mapping", "approve", theirs, "--file", contacts_file),
        ("mapping", "reject", theirs, "--file", contacts_file),
        ("mapping", "withdraw", theirs, "--file", contacts_file),
        ("review", "show", "1"),
        ("review", "confirm", "1"),
        ("review", "split", "a:2:contact", "--submission", theirs),
        ("review", "patterns", "--submission", theirs),
        ("review", "approve-all", "--rule", "name_alone", "--submission", theirs),
        ("review", "reject-all", "--rule", "name_alone", "--submission", theirs),
        ("merge", "undo", "1"),
        ("merge", "undo-pair", "a:2:contact", "b:2:contact", "--submission", theirs),
    ):
        cli(*command, "--firm", SECOND, code=1)
    # An exception is only recorded against a firm that has it, and its history is that firm's.
    unknown = "MC000000:balance:crm"
    for command in (
        ("assign", unknown, "--to", "Sam", "--by", "Sam"),
        ("note", unknown, "--why", "w", "--by", "Sam"),
        ("accept", unknown, "--why", "w", "--by", "Sam"),
        ("fixed", unknown, "--by", "Sam"),
        ("reopen", unknown, "--by", "Sam"),
    ):
        cli("reconcile", *command, "--firm", SECOND, code=1)
    assert cli("reconcile", "history", unknown, "--firm", SECOND) == "nothing has been recorded\n"
    cli("reconcile", "rules", "set", "--order", "crm,custodian,book_of_business", "--firm", SECOND)
    assert cli("review", "conflicts", "--firm", SECOND) == "0 disagreements wait for a lead\n"
    assert "submission" in cli("review", "progress", "--firm", SECOND)
    cli("settings", "set", "--mapping", "0.9", "--firm", SECOND)
    assert every_stored_row(url, FIRST) == first_stored
    assert "thresholds set" in cli("history", "--firm", SECOND)
    assert cli("history", "--firm", FIRST) == "0 entries\n"

    # The list of firms is the one thing that shows them all: each with only its own count.
    assert cli("firms", "list").splitlines() == [
        f"{FIRST}: 1 submission",
        f"{SECOND}: 2 submissions",
    ]

    # A command added later has to be walked here before this passes.
    assert cli.ran == cli.known - NO_FIRM_DATA
