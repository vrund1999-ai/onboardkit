"""Holdings add up to balances in every generated dataset, and ``check`` says when they do not."""

import csv
import json
import shutil
from pathlib import Path

import pytest
from typer.testing import CliRunner

from onboardkit.datagen.answer_keys.checks import check_truth, compares_exported_holdings
from onboardkit.datagen.cli import app
from onboardkit.datagen.config import resolve_config
from onboardkit.datagen.pipeline import DatasetResult, generate_dataset
from onboardkit.datagen.standard import STANDARD_DATASETS, standard_config

runner = CliRunner()


@pytest.fixture(scope="module")
def clean(tmp_path_factory: pytest.TempPathFactory) -> DatasetResult:
    return generate_dataset(resolve_config("clean", "sample", 42), tmp_path_factory.mktemp("c"))


def copy_of(dataset: DatasetResult, tmp_path: Path) -> Path:
    target = tmp_path / "copy"
    shutil.copytree(dataset.path, target)
    return target


@pytest.mark.parametrize("preset", ["clean", "typical", "nightmare"])
def test_every_preset_reconciles_and_check_says_so(tmp_path: Path, preset: str) -> None:
    result = generate_dataset(resolve_config(preset, "sample", 42), tmp_path)
    assert check_truth(result.path) == []
    assert compares_exported_holdings(result.path) is (preset == "clean")
    shown = runner.invoke(app, ["check", str(result.path)])
    assert shown.exit_code == 0
    assert "ok: holdings reconcile to balances" in shown.output


@pytest.mark.parametrize(
    "name",
    [pytest.param(n, marks=pytest.mark.slow) if n == "demo" else n for n in STANDARD_DATASETS],
)
def test_standard_datasets_reconcile(tmp_path: Path, name: str) -> None:
    result = generate_dataset(standard_config(name), tmp_path)
    assert check_truth(result.path) == []


@pytest.mark.parametrize("seed", [1, 7])
def test_exports_reconcile_through_every_amount_format(tmp_path: Path, seed: int) -> None:
    config = resolve_config(
        "clean",
        "sample",
        seed,
        overrides={"mess": {"formats": {"enabled": True, "intensity": 1.0}}},
    )
    result = generate_dataset(config, tmp_path)
    assert compares_exported_holdings(result.path)
    assert check_truth(result.path) == []


def test_altered_truth_holdings_fail_and_name_the_account(
    clean: DatasetResult, tmp_path: Path
) -> None:
    copy = copy_of(clean, tmp_path)
    path = copy / "truth" / "firm.json"
    firm = json.loads(path.read_text(encoding="utf-8"))
    victim = firm["holdings"][0]
    victim["value"] = "1.00"
    path.write_text(json.dumps(firm), encoding="utf-8")
    result = runner.invoke(app, ["check", str(copy)])
    assert result.exit_code != 0
    assert f"{victim['account_id']}: holdings sum to" in result.output


def test_an_altered_exported_position_fails_and_names_the_account(
    clean: DatasetResult, tmp_path: Path
) -> None:
    copy = copy_of(clean, tmp_path)
    path = copy / "exports" / "custodian" / "custodian_positions.csv"
    with path.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.reader(handle))
    rows[3][6] = "1.00"  # the first data row's market value
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        csv.writer(handle, quoting=csv.QUOTE_ALL).writerows(rows)
    details = [str(p) for p in check_truth(copy)]
    assert any("ACCT-000001: exported positions sum to" in d for d in details), details
