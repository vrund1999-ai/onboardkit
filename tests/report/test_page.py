"""The report saved as a page (E15-S3)."""

import re
from collections.abc import Iterator
from html.parser import HTMLParser
from pathlib import Path

import pytest
from typer.testing import CliRunner

from onboardkit.cli import app
from onboardkit.datagen.config import resolve_config
from onboardkit.datagen.pipeline import generate_dataset
from onboardkit.db import migrate
from onboardkit.db.engine import make_engine
from onboardkit.lineage.rows import place
from onboardkit.report.attention import report_attention
from onboardkit.report.rows import NOT_DATA, NOT_USED, counts, report_rows, row_ranges
from onboardkit.report.words import reason_words
from onboardkit.standardize.build import COPY, DISAGREES, NO_KEY, UNKNOWN_CONTACT

FIRM = "First"
runner = CliRunner()


def run(*arguments: str) -> tuple[int, str]:
    result = runner.invoke(app, list(arguments))
    return result.exit_code, result.output


class Page(HTMLParser):
    """The elements and the text a browser would show."""

    def __init__(self, document: str) -> None:
        super().__init__()
        self.tags: set[str] = set()
        self.attributes: set[str] = set()
        self.text: list[str] = []
        self.feed(document)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.tags.add(tag)
        self.attributes |= {name for name, _ in attrs}

    def handle_data(self, data: str) -> None:
        self.text.append(data)


@pytest.fixture
def url(test_database_url: str, monkeypatch: pytest.MonkeyPatch) -> Iterator[str]:
    monkeypatch.setenv("ONBOARDKIT_DATABASE_URL", test_database_url)
    migrate.upgrade(test_database_url)
    try:
        yield test_database_url
    finally:
        migrate.downgrade(test_database_url)


def test_every_reason_is_said_in_plain_words() -> None:
    for reason in (NO_KEY, UNKNOWN_CONTACT, COPY, DISAGREES + "city"):
        assert reason_words(NOT_USED, reason) != reason
    assert reason_words(NOT_DATA, "blank: blank row") == "Blank row"


@pytest.mark.db
def test_the_page_has_everything_the_printed_report_has(url: str, tmp_path: Path) -> None:
    exports = generate_dataset(resolve_config("nightmare", 5, 9), tmp_path / "data").path
    exports /= "exports"
    assert run("ingest", str(exports), "--firm", FIRM)[0] == 0
    assert run("standardize", "1", "--firm", FIRM)[0] == 0
    out = tmp_path / "report.html"
    code, output = run("report", "1", "--firm", FIRM, "--out", str(out))
    assert code == 0 and output == f"report written to {out}\n", output
    page = Page(out.read_text(encoding="utf-8"))
    shown = set(page.text)

    engine = make_engine(url)
    try:
        accounted = report_rows(engine, FIRM, 1)
        found = report_attention(engine, FIRM, 1)
    finally:
        engine.dispose()
    for file in accounted.files:
        assert file.path in shown
        for count in counts(file.rows):
            assert row_ranges(count.rows) in shown
            assert f"{len(count.rows):,}" in shown
    for value in found.flagged:
        assert place(value.file, value.sheet, value.row_number) in shown
        assert value.original in shown
    for repeat in found.repeats:
        assert repeat.where in shown and repeat.first in shown
    for changed in found.changed:
        assert f"{changed.count:,}" in shown
    assert f"{len(found.flagged):,}" in shown

    assert str(tmp_path) not in out.read_text(encoding="utf-8")
    assert page.tags.isdisjoint({"script", "link", "img", "iframe", "a"})
    assert page.attributes.isdisjoint({"src", "href"})


@pytest.mark.db
def test_the_file_is_safe_stable_and_never_replaced_unasked(url: str, tmp_path: Path) -> None:
    folder = tmp_path / "in"
    folder.mkdir()
    name = "<script>alert(1)</script>"
    (folder / "crm_contacts.csv").write_text(
        f"contact_id,first_name,last_name,date_of_birth\nC1,Ann,Example,{name}\n",
        encoding="utf-8",
    )
    assert run("ingest", str(folder), "--firm", "<b>Firm & Co</b>")[0] == 0
    firm = ("--firm", "<b>Firm & Co</b>")
    assert run("standardize", "1", *firm, "--as-of", "2025-12-31")[0] == 0
    out = tmp_path / "report.html"
    assert run("report", "1", *firm, "--out", str(out))[0] == 0
    first = out.read_bytes()
    page = Page(first.decode("utf-8"))
    assert page.tags.isdisjoint({"script", "b"})
    assert name in page.text and "Intake report: <b>Firm & Co</b>" in page.text
    assert not re.search(rb"\d{2}:\d{2}:\d{2}", first)  # no clock time

    # The same submission, built again, gives the same bytes.
    assert run("standardize", "1", *firm, "--as-of", "2025-12-31")[0] == 0
    out.write_bytes(b"keep me")
    code, output = run("report", "1", *firm, "--out", str(out))
    assert code == 1 and "use --overwrite" in output, output
    assert out.read_bytes() == b"keep me"
    assert run("report", "1", *firm, "--out", str(out), "--overwrite")[0] == 0
    assert out.read_bytes() == first

    code, output = run("report", "1", *firm, "--out", str(tmp_path / "none" / "r.html"))
    assert code == 1 and "cannot write" in output, output
