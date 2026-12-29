"""Rows and lineage are compared with the answer key, and damage is found (E16-S1)."""

import shutil
from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy import Engine, delete, insert, select, update
from typer.testing import CliRunner

from onboardkit.cli import app
from onboardkit.datagen.config import resolve_config
from onboardkit.datagen.pipeline import DatasetResult, generate_dataset
from onboardkit.db import migrate
from onboardkit.db.engine import make_engine
from onboardkit.evaluate.check import RowsAndLineage, check_rows_and_lineage
from onboardkit.ingest.files import SubmissionError
from onboardkit.ingest.submit import submit
from onboardkit.model import tables as t
from onboardkit.standardize.apply import standardize

FIRM = "First"
pytestmark = pytest.mark.db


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


def load(engine: Engine, dataset: Path) -> int:
    submission, _ = submit(engine, dataset / "exports", FIRM)
    standardize(engine, FIRM, submission.id)
    return submission.id


def findings(found: RowsAndLineage) -> list[str]:
    return [*found.lost, *found.unknown, *found.misplaced, *found.uncited]


@pytest.mark.parametrize("preset", ["clean", "typical", "nightmare"])
def test_the_sample_datasets_lose_and_misplace_nothing(
    engine: Engine, tmp_path: Path, preset: str
) -> None:
    dataset = generate_dataset(resolve_config(preset, "sample", 42), tmp_path).path
    found = check_rows_and_lineage(engine, FIRM, load(engine, dataset), dataset)
    assert findings(found) == []
    assert found.rows_expected > 100
    assert found.citations > found.facts > 100


def test_damage_to_the_loaded_data_is_found(engine: Engine, sample_dataset: DatasetResult) -> None:
    number = load(engine, sample_dataset.path)
    r, o, c, a = t.source_record.c, t.value_origin.c, t.client.c, t.account_owner.c
    with engine.begin() as connection:
        # A data row read as something else.
        linked = connection.execute(
            select(r.id)
            .where(r.file == "crm/crm_linked_accounts.csv", r.role == "data")
            .order_by(r.id.desc())
        ).scalar()
        connection.execute(update(t.source_record).where(r.id == linked).values(role="blank"))
        # One account's type cited to another account's row.
        types = connection.execute(
            select(o.id, o.source_record_id)
            .where(o.fact == "type", o.column_name == "Acct Type")
            .order_by(o.id)
        ).all()
        connection.execute(
            update(t.value_origin)
            .where(o.id == types[0].id)
            .values(source_record_id=types[1].source_record_id)
        )
        # A fact with nothing behind it.
        connection.execute(delete(t.value_origin).where(o.fact == "email", o.id == (
            select(o.id).where(o.fact == "email").order_by(o.id).limit(1).scalar_subquery()
        )))  # fmt: skip
        # A client moved to another household.
        households = connection.execute(select(t.household.c.id).order_by(t.household.c.id))
        first, second = households.scalars().all()[:2]
        member = connection.execute(select(c.id).where(c.household_id == first)).scalar()
        connection.execute(update(t.client).where(c.id == member).values(household_id=second))
        # An owner who does not own the account.
        owned = connection.execute(select(a.account_id, a.client_id, a.firm_id)).all()
        account = owned[0].account_id
        stranger = next(
            row.client_id
            for row in owned
            if (account, row.client_id) not in {(x.account_id, x.client_id) for x in owned}
        )
        connection.execute(
            insert(t.account_owner).values(
                firm_id=owned[0].firm_id, account_id=account, client_id=stranger
            )
        )
    found = check_rows_and_lineage(engine, FIRM, number, sample_dataset.path)

    (lost,) = found.lost
    assert lost.startswith("crm/crm_linked_accounts.csv row") and lost.endswith("not data")
    assert any(", type: cites custodian/" in line for line in found.misplaced)
    assert any(", household: cites crm/" in line for line in found.misplaced)
    assert any("does not own it" in line for line in found.misplaced)
    assert any(line.endswith("email: no row is cited") for line in found.uncited)


def test_a_row_that_was_never_loaded_is_lost(engine: Engine, sample_dataset: DatasetResult) -> None:
    number = load(engine, sample_dataset.path)
    r = t.source_record.c
    with engine.begin() as connection:
        row = connection.execute(
            select(r.id, r.row_number)
            .where(r.file == "custodian/custodian_positions.csv", r.role == "data")
            .order_by(r.row_number.desc())
        ).first()
        assert row
        connection.execute(update(t.source_record).where(r.id == row.id).values(row_number=9999))
    found = check_rows_and_lineage(engine, FIRM, number, sample_dataset.path)
    assert found.lost == (f"custodian/custodian_positions.csv row {row.row_number}: not loaded",)
    assert found.unknown == ("custodian/custodian_positions.csv row 9999",)


def test_a_submission_of_other_files_is_refused(
    engine: Engine, sample_dataset: DatasetResult, tmp_path: Path
) -> None:
    changed = tmp_path / "changed"
    shutil.copytree(sample_dataset.path, changed)
    contacts = changed / "exports" / "crm" / "crm_contacts.csv"
    contacts.write_bytes(b"".join(contacts.read_bytes().splitlines(keepends=True)[:-1]))
    number = load(engine, changed)
    with pytest.raises(SubmissionError, match=r"not the exports of .*crm/crm_contacts.csv differ"):
        check_rows_and_lineage(engine, FIRM, number, sample_dataset.path)


def test_the_command_prints_the_counts_and_refuses_a_folder_without_a_key(
    engine: Engine, sample_dataset: DatasetResult
) -> None:
    number = str(load(engine, sample_dataset.path))
    runner = CliRunner()
    result = runner.invoke(app, ["score", number, str(sample_dataset.path), "--firm", FIRM])
    assert result.exit_code == 0, result.output
    assert "in the answer key, 0 lost" in result.output
    assert "checked, 0 misplaced" in result.output
    exports = str(sample_dataset.path / "exports")
    result = runner.invoke(app, ["score", number, exports, "--firm", FIRM])
    assert result.exit_code == 1
    assert "is not a generated dataset" in result.output
