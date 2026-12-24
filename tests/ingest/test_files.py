"""Every exported file is recognized by its content, and nothing is skipped silently."""

import shutil
from pathlib import Path

import pytest

from onboardkit.datagen.config import resolve_config
from onboardkit.datagen.pipeline import DatasetResult, generate_dataset
from onboardkit.datagen.standard import standard_config
from onboardkit.ingest.files import SubmissionError, fingerprint, scan
from onboardkit.ingest.read import Row, UnreadableFileError, read_rows
from onboardkit.ingest.recognize import load_layouts, recognize

EXPECTED = {
    "book_of_business/book_of_business.xlsx": ("book_of_business", "book_of_business"),
    "crm/crm_contacts.csv": ("crm", "crm_contacts"),
    "crm/crm_linked_accounts.csv": ("crm", "crm_linked_accounts"),
    "custodian/custodian_accounts.csv": ("custodian", "custodian_accounts"),
    "custodian/custodian_positions.csv": ("custodian", "custodian_positions"),
}


def identified(folder: Path, sources: dict[str, str] | None = None) -> dict[str, tuple[str, str]]:
    return {f.path: (str(f.source), str(f.layout)) for f in scan(folder, sources)}


@pytest.fixture
def exports(sample_dataset: DatasetResult, tmp_path: Path) -> Path:
    target = tmp_path / "exports"
    shutil.copytree(sample_dataset.path / "exports", target)
    return target


@pytest.mark.parametrize("preset", ["clean", "typical", "nightmare"])
@pytest.mark.parametrize("seed", [1, 42])
def test_every_export_is_recognized_at_every_mess_level(
    tmp_path: Path, preset: str, seed: int
) -> None:
    result = generate_dataset(resolve_config(preset, "sample", seed), tmp_path)
    assert identified(result.path / "exports") == EXPECTED


@pytest.mark.slow
def test_the_demo_dataset_is_recognized(tmp_path: Path) -> None:
    result = generate_dataset(standard_config("demo"), tmp_path)
    assert identified(result.path / "exports") == EXPECTED


def test_file_names_play_no_part(exports: Path) -> None:
    (exports / "custodian" / "custodian_accounts.csv").rename(exports / "crm" / "data (3).csv")
    assert identified(exports)["crm/data (3).csv"] == ("custodian", "custodian_accounts")


def test_unknown_and_unreadable_files_are_listed_with_a_reason(exports: Path) -> None:
    (exports / "other.csv").write_text("a,b\n1,2\n", encoding="utf-8")
    (exports / "notes.txt").write_text("hello", encoding="utf-8")
    (exports / "latin.csv").write_bytes(b"name\n\x81\x8d\n")
    (exports / "broken.xlsx").write_bytes(b"not a workbook")
    both = "contact_id,first_name,last_name,account_number\n"
    (exports / "both.csv").write_text(both, encoding="utf-8")
    files = {f.path: f for f in scan(exports)}
    assert files["other.csv"].problem == "unrecognized"
    assert "no known header" in files["other.csv"].detail
    assert "more than one layout" in files["both.csv"].detail
    assert (files["notes.txt"].problem, files["notes.txt"].detail) == (
        "unreadable",
        "not a CSV or Excel (.xlsx) file",
    )
    assert files["latin.csv"].detail == "not UTF-8, UTF-16 or Windows-1252 text"
    assert files["broken.xlsx"].detail == "not a readable Excel workbook"
    assert {
        p: (str(f.source), str(f.layout)) for p, f in files.items() if not f.problem
    } == EXPECTED


def test_a_stated_source_overrules_recognition(exports: Path) -> None:
    (exports / "other.csv").write_text("a,b\n1,2\n", encoding="utf-8")
    files = {f.path: f for f in scan(exports, {"other.csv": "crm"})}
    assert (files["other.csv"].source, files["other.csv"].problem) == ("crm", None)
    overruled = identified(exports, {"crm/crm_contacts.csv": "custodian"})
    assert overruled["crm/crm_contacts.csv"] == ("custodian", "None")


@pytest.mark.parametrize(
    ("sources", "message"),
    [({"nope.csv": "crm"}, "not there"), ({"crm/crm_contacts.csv": "bank"}, "unknown source")],
)
def test_a_wrong_statement_is_refused(exports: Path, sources: dict[str, str], message: str) -> None:
    with pytest.raises(SubmissionError, match=message):
        scan(exports, sources)


def test_the_answer_key_is_never_accepted(sample_dataset: DatasetResult) -> None:
    for folder in (sample_dataset.path, sample_dataset.path / "truth"):
        with pytest.raises(SubmissionError, match="answer key"):
            scan(folder)


def test_a_missing_or_empty_folder_is_refused(tmp_path: Path) -> None:
    with pytest.raises(SubmissionError, match="not a folder"):
        scan(tmp_path / "absent")
    with pytest.raises(SubmissionError, match="no files"):
        scan(tmp_path)


def test_the_fingerprint_follows_content_and_source(exports: Path) -> None:
    first = fingerprint(scan(exports))
    assert fingerprint(scan(exports)) == first
    stated = scan(exports, {"crm/crm_contacts.csv": "custodian"})
    assert fingerprint(stated) != first
    with (exports / "crm" / "crm_contacts.csv").open("a", encoding="utf-8") as handle:
        handle.write("\n")
    assert fingerprint(scan(exports)) != first


def test_csv_rows_are_numbered_by_the_line_they_start_on(tmp_path: Path) -> None:
    path = tmp_path / "a.csv"
    path.write_bytes(b'\xef\xbb\xbfa,b\r\n"two\r\nlines",007\r\n\r\nx,"1,000 "\r\n')
    assert read_rows(path) == [
        Row(None, 1, ["a", "b"]),
        Row(None, 2, ["two\r\nlines", "007"]),
        Row(None, 4, []),
        Row(None, 5, ["x", "1,000 "]),
    ]
    path.write_text('a,"unfinished\n', encoding="utf-8")
    with pytest.raises(UnreadableFileError, match="well-formed"):
        read_rows(path)


def test_the_layouts_name_real_sources(exports: Path, tmp_path: Path) -> None:
    assert len(load_layouts()) == 5
    bad = tmp_path / "bad.yaml"
    bad.write_text("layouts:\n- {name: x, source: bank, headers: [a]}\n", encoding="utf-8")
    with pytest.raises(ValueError, match="unknown source kinds"):
        load_layouts(bad)
    assert recognize(exports / "crm" / "crm_contacts.csv").layout == "crm_contacts"
