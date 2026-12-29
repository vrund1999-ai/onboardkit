"""What may be sent to the AI service (E18-S1)."""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path

import pytest
from pydantic import ValidationError

from onboardkit.assist.payload import (
    MAX_LENGTH,
    MAX_SAMPLES,
    ColumnSamples,
    ColumnsPayload,
    Outcome,
    TextFact,
    column_samples,
    mask,
    match_payload,
    to_json,
)
from onboardkit.datagen.config import resolve_config
from onboardkit.datagen.pipeline import build_rows, generate_dataset
from onboardkit.ingest.read import read_rows


@pytest.mark.parametrize(
    ("value", "sent"),
    [
        ("MC143753", "MC999999"),
        ("12/31/2025", "99/99/9999"),
        ("$1,577,400.00", "$9,999,999.99"),
        ("(659) 555-0190", "(999) 999-9999"),
        ("\uff13\uff15\uff17\uff16 and \u00b2", "9999 and 9"),  # wide and superscript digits too
        ("Arnold, Bruce", "Arnold, Bruce"),
    ],
)
def test_every_digit_is_masked(value: str, sent: str) -> None:
    assert mask(value) == sent


def test_samples_are_few_short_different_and_free_of_row_order() -> None:
    values = [f"name {letter}" for letter in "abcdefghij"] + ["", "  ", "x" * 200]
    first = column_samples(1, "Name", values)
    assert first == column_samples(1, "Name", list(reversed(values)) + values)
    assert len(first.samples) == MAX_SAMPLES
    assert all(0 < len(sample) <= MAX_LENGTH for sample in first.samples)
    assert column_samples(1, "Acct #", ["MC000001", "MC999998"]).samples == ("MC999999",)


def test_a_header_keeps_its_own_numbers_but_not_an_identifier() -> None:
    assert column_samples(1, "Owner 1", []).header == "Owner 1"
    assert column_samples(1, " MC143753 ", []).header == "MC999999"


def test_a_match_carries_outcomes_instead_of_dates_and_numbers() -> None:
    payload = match_payload(
        "person",
        {"first_name": ("Bill", "William"), "email": ("bill89@example.com", None)},
        {"date_of_birth": Outcome.SAME, "tax_id": Outcome.MISSING},
    )
    sent = to_json(payload)
    assert "bill99@example.com" in sent and "89" not in sent
    assert '{"fact":"date_of_birth","outcome":"same"}' in sent


def test_nothing_can_be_built_around_the_rule() -> None:
    with pytest.raises(ValidationError) as refused:
        ColumnSamples(position=1, header="Acct #", samples=("MC143753",))
    assert "143753" not in str(refused.value)
    for build in (
        lambda: ColumnSamples(position=1, header="h", samples=tuple("abcdef")),
        lambda: ColumnSamples(position=1, header="MC143753", samples=()),
        lambda: TextFact(fact="street", left="9 Elm", right="12 Elm"),
        lambda: TextFact(fact="date_of_birth", left="x", right="x"),  # type: ignore[arg-type]
        lambda: ColumnsPayload(columns=(), note="extra"),  # type: ignore[call-arg]
    ):
        with pytest.raises(ValidationError):
            build()


def test_no_account_number_or_tax_id_of_a_messy_firm_is_sent(tmp_path: Path) -> None:
    config = resolve_config("nightmare", "sample", 42)
    firm = build_rows(config).firm
    secrets = {"".join(c for c in a.account_number if c.isdigit()) for a in firm.accounts}
    secrets |= {person.tax_id_last4 for person in firm.people}
    secrets -= {"9999"}  # what a masked value looks like

    exports = generate_dataset(config, tmp_path).path / "exports"
    columns: dict[tuple[str, str | None, int], list[str]] = defaultdict(list)
    for path in sorted(p for p in exports.rglob("*") if p.is_file()):
        for row in read_rows(path):
            for position, cell in enumerate(row.cells):
                columns[path.name, row.sheet, position].append(cell)
    # Each column as a whole, then every single value, header rows and title lines included.
    payloads = [column_samples(k[2], v[0], v) for k, v in columns.items()]
    payloads += [column_samples(0, value, [value]) for v in columns.values() for value in v]
    assert len(payloads) > 1000 and secrets

    sent = to_json(ColumnsPayload(columns=tuple(payloads)))
    assert [secret for secret in sorted(secrets) if secret in sent] == []
