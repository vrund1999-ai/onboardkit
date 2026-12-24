"""Common encodings load, and identifiers keep the form they are shown in."""

from pathlib import Path

import pytest
from openpyxl import Workbook

from onboardkit.ingest.read import Row, UnreadableFileError, read_file, read_rows

CONTENT = "contact_id,first_name,last_name\r\n007,Zoë,“Núñez”\r\n"
EXPECTED = [
    Row(None, 1, ["contact_id", "first_name", "last_name"]),
    Row(None, 2, ["007", "Zoë", "“Núñez”"]),
]


@pytest.mark.parametrize(
    ("codec", "reported"),
    [
        ("utf-8", "utf-8"),
        ("utf-8-sig", "utf-8"),
        ("utf-16", "utf-16"),
        ("cp1252", "windows-1252"),
    ],
)
def test_the_same_content_reads_the_same_in_every_encoding(
    tmp_path: Path, codec: str, reported: str
) -> None:
    # Curly quotes inside an unquoted field are ordinary characters to CSV.
    path = tmp_path / "a.csv"
    path.write_bytes(CONTENT.encode(codec))
    assert read_file(path) == (EXPECTED, reported)


@pytest.mark.parametrize(
    ("data", "reason"),
    [
        (b"\x00\x01\x02PNG", "NUL characters"),
        (b"a\n\x81\x8d\n", "Windows-1252"),
        (b"\xff\xfea", "Windows-1252"),
    ],
)
def test_binary_and_undecodable_files_are_refused(tmp_path: Path, data: bytes, reason: str) -> None:
    path = tmp_path / "a.csv"
    path.write_bytes(data)
    with pytest.raises(UnreadableFileError, match=reason):
        read_file(path)


def test_workbook_numbers_keep_leading_zeros_and_lose_no_digits(tmp_path: Path) -> None:
    workbook = Workbook()
    sheet = workbook.active
    assert sheet is not None
    cells = [
        (42, "000000"),
        ("000123", "@"),
        ("$1,000.50 ", "General"),
        (123456789012345, "General"),
        (1000000.0, "#,##0.00"),
        (0.00001, "General"),
        (True, "General"),
        (-5, "000"),
    ]
    for column, (value, number_format) in enumerate(cells, 1):
        sheet.cell(row=1, column=column, value=value).number_format = number_format
    path = tmp_path / "a.xlsx"
    workbook.save(path)
    assert read_rows(path)[0].cells == [
        "000042", "000123", "$1,000.50 ", "123456789012345", "1000000", "0.00001", "True", "-5",
    ]  # fmt: skip
    assert read_file(path).encoding is None
