"""What needs a person: flags, missing facts and repeated keys (E15-S2)."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy import Engine
from typer.testing import CliRunner

from onboardkit.cli import app
from onboardkit.datagen.config import resolve_config
from onboardkit.datagen.pipeline import generate_dataset
from onboardkit.db import migrate
from onboardkit.db.engine import make_engine
from onboardkit.ingest.submit import submit
from onboardkit.lineage.rows import trace_row
from onboardkit.report.attention import MEANINGS, report_attention
from onboardkit.standardize import amounts, categories, contact, dates, identifiers, names, result
from onboardkit.standardize.apply import standardize
from onboardkit.standardize.build import COPY, DISAGREES

FIRM = "First"
runner = CliRunner()
CONTACTS = "crm_contacts.csv"


@pytest.fixture
def engine(test_database_url: str, monkeypatch: pytest.MonkeyPatch) -> Iterator[Engine]:
    monkeypatch.setenv("ONBOARDKIT_DATABASE_URL", test_database_url)
    migrate.upgrade(test_database_url)
    opened = make_engine(test_database_url)
    try:
        yield opened
    finally:
        opened.dispose()
        migrate.downgrade(test_database_url)


def build(engine: Engine, folder: Path, **files: str) -> int:
    folder.mkdir()
    for name, text in files.items():
        (folder / f"{name}.csv").write_text(text, encoding="utf-8")
    number = submit(engine, folder, FIRM)[0].id
    standardize(engine, FIRM, number, dates.date(2025, 12, 31))
    return number


def test_every_flag_has_plain_words() -> None:
    modules = (amounts, categories, contact, dates, identifiers, names, result)
    named = [
        "UNREADABLE",
        "AMBIGUOUS",
        "DAY_FIRST",
        "TWO_DIGIT_YEAR",
        "APPROXIMATE",
        "ROUNDED",
        "PADDED",
        "UNKNOWN",
        "IMPRECISE",
        "UNSPLIT",
        "RECASED",
        "ORDER_ASSUMED",
    ]
    flags = {getattr(m, name) for m in modules for name in named if hasattr(m, name)}
    assert len(flags) == len(named)
    assert flags | {"unknown_suffix"} == set(MEANINGS)


@pytest.mark.db
def test_a_contact_id_used_for_two_people_is_a_disagreement(engine: Engine, tmp_path: Path) -> None:
    number = build(
        engine,
        tmp_path / "in",
        crm_contacts="contact_id,first_name,last_name,email,household_id\n"
        "C1,Ann,Example,,H1\n"
        "C1,Bob,Sample,bob@example.com,H1\n"  # another person: nothing of theirs is taken
        "C1,Ann,Example,,H1\n"  # a copy
        "C2,Cy,Example,,H1\n"
        "C2,Cy,Example,cy@example.com,H1\n",  # fills a gap: used
        crm_linked_accounts="contact_id,account_number,account_type\n"
        "C1,MC000001,Roth IRA\n"
        "C1,MC000001,Traditional IRA\n",
    )
    found = report_attention(engine, FIRM, number)
    told = {(r.where, r.reason, r.first, r.copy) for r in found.repeats}
    assert told == {
        (
            f"{CONTACTS} row 3",
            DISAGREES + "first_name, last_name",
            f"{CONTACTS} row 2",
            False,
        ),
        (f"{CONTACTS} row 4", COPY, f"{CONTACTS} row 2", True),
        (
            "crm_linked_accounts.csv row 3",
            DISAGREES + "account_type",
            "crm_linked_accounts.csv row 2",
            False,
        ),
    }
    second = trace_row(engine, FIRM, CONTACTS, 3)
    assert second.reason == DISAGREES + "first_name, last_name" and not second.became
    assert second.repeats == f"{CONTACTS} row 2"
    filled = trace_row(engine, FIRM, CONTACTS, 6)
    assert filled.reason is None and filled.became[0].facts == ("email",)

    result_ = runner.invoke(app, ["report", str(number), "--firm", FIRM])
    assert result_.exit_code == 0, result_.output
    assert "repeated keys: 2 disagreeing, 1 adding nothing" in result_.output
    assert f"{CONTACTS} row 3: disagrees" in result_.output
    assert f"{CONTACTS} row 4" not in result_.output  # copies are listed with --rows
    again = runner.invoke(app, ["trace", "row", CONTACTS, "3", "--firm", FIRM])
    assert f"first seen: {CONTACTS} row 2" in again.output, again.output


@pytest.mark.db
def test_repeated_balances_and_missing_facts(engine: Engine, tmp_path: Path) -> None:
    number = build(
        engine,
        tmp_path / "in",
        custodian_accounts="Acct #,Account Title,Acct Type,Status,Open Date,Market Value,"
        "Value As Of,Owner 1,Owner 2,Mail Addr,TIN Last4\n"
        'MC000001,T,,Open,2020-01-01,100.00,2025-12-31,"Example, Ann",,,1234\n'
        'MC000001,T,,Open,2020-01-01,200.00,2025-12-31,"Example, Ann",,,1234\n',
        crm_contacts="contact_id,first_name,last_name,household_id\nC1,Ann,,H1\n",
    )
    found = report_attention(engine, FIRM, number)
    assert [(r.reason, r.copy) for r in found.repeats] == [(DISAGREES + "Market Value", False)]
    missing = {(m.entity, m.fact) for m in found.missing}
    assert missing == {("account", "type"), ("client", "last_name"), ("household", "name")}
    assert all(m.where for m in found.missing)


@pytest.mark.db
@pytest.mark.parametrize("preset", ["clean", "nightmare"])
def test_every_flagged_value_is_listed_once(engine: Engine, tmp_path: Path, preset: str) -> None:
    exports = generate_dataset(resolve_config(preset, 5, 9), tmp_path).path / "exports"
    number = submit(engine, exports, FIRM)[0].id
    outcome = standardize(engine, FIRM, number)
    found = report_attention(engine, FIRM, number)
    expected = {
        (file.path, f.sheet, f.row_number, f.column, f.flags)
        for file in outcome.files
        for f in file.flagged
    }
    listed = [(v.file, v.sheet, v.row_number, v.column, v.flags) for v in found.flagged]
    assert len(listed) == len(set(listed)) and set(listed) == expected
    assert sum(item.count for item in found.changed) == sum(f.changed for f in outcome.files)
