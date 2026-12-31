"""The tables match the model definition and keep the rules of the data model. No server needed."""

import re
from pathlib import Path

import pytest
from sqlalchemy import Float, Numeric

from onboardkit.model.concept_map import load_concept_map
from onboardkit.model.entities import ENTITIES, REQUIRED
from onboardkit.model.tables import FACT_COLUMNS, metadata

# Tables that hold relationships or bookkeeping rather than one entity of entities.py.
SUPPORTING = {
    "source_system",
    "account_owner",
    "alias",
    "value_origin",
    "submission",
    "submission_file",
    "match_candidate",
    "match_evidence",
    "ai_exchange",
    "column_mapping",
    "match_suggestion",
    "match_decision",
    "firm_setting",
    "threshold_merge",
    "decision_log",
    "exception_log",
    "source_health",
}
# Columns that tie rows together and are not facts of their own.
STRUCTURAL = {"id", "firm_id", "household_id", "account_id", "submission_file_id"}
# What intake records about a stored row, as opposed to what the row says.
STRUCTURAL |= {"role", "role_reason", "filled", "standardized", "unused_reason", "repeat_of_id"}


def every_fact() -> set[tuple[str, str]]:
    return {(entity, fact) for entity, facts in ENTITIES.items() for fact in facts}


def test_every_fact_of_the_model_has_a_column_and_no_other_fact_does() -> None:
    assert set(FACT_COLUMNS) == every_fact()
    for fact, (table, column) in FACT_COLUMNS.items():
        assert column in metadata.tables[table].columns, fact


def test_every_entity_table_column_is_a_fact_or_structural() -> None:
    assert set(metadata.tables) == set(ENTITIES) | SUPPORTING
    stored = set(FACT_COLUMNS.values())
    for entity in ENTITIES:
        for column in metadata.tables[entity].columns:
            assert (entity, column.name) in stored or column.name in STRUCTURAL, column


def test_every_mapped_concept_has_somewhere_to_be_stored() -> None:
    for mapping in load_concept_map().mappings:
        if mapping.carried:
            assert (mapping.entity, mapping.fact) in FACT_COLUMNS, mapping.concept


@pytest.mark.parametrize("name", sorted(set(metadata.tables) - {"firm"}))
def test_every_table_but_firm_requires_a_firm(name: str) -> None:
    column = metadata.tables[name].columns["firm_id"]
    assert not column.nullable
    assert "firm.id" in {key.target_fullname for key in column.foreign_keys}


@pytest.mark.parametrize("name", sorted(metadata.tables))
def test_references_stay_inside_one_firm_and_never_cascade(name: str) -> None:
    for constraint in metadata.tables[name].foreign_key_constraints:
        assert constraint.ondelete == "RESTRICT", constraint.name
        if constraint.referred_table.name != "firm":
            pairs = [(e.parent.name, e.column.name) for e in constraint.elements]
            assert pairs[0] == ("firm_id", "firm_id"), constraint.name


@pytest.mark.parametrize("name", sorted(metadata.tables))
def test_every_id_column_is_a_reference(name: str) -> None:
    """A column naming another row without a reference could name another firm's."""
    table = metadata.tables[name]
    for column in table.columns:
        if column.name.endswith("_id"):
            assert column.foreign_keys, column


def test_money_and_quantities_are_exact_numbers() -> None:
    columns = [c for table in metadata.tables.values() for c in table.columns]
    assert not [c for c in columns if isinstance(c.type, Float)]
    for fact in [("balance", "amount"), ("holding", "value"), ("holding", "quantity")]:
        table, column = FACT_COLUMNS[fact]
        assert isinstance(metadata.tables[table].columns[column].type, Numeric), fact


def test_the_required_facts_are_those_the_document_lists() -> None:
    page = (Path(__file__).parents[2] / "docs" / "data-model.md").read_text(encoding="utf-8")
    table = page.split("## Required and optional facts")[1].split("\n## ")[0]
    listed = {}
    for line in table.splitlines():
        cells = [cell.strip() for cell in line.split("|")[1:-1]]
        if len(cells) != 3 or cells[0] in ("Entity", "---"):
            continue
        entity = cells[0].lower().replace(" ", "_")
        names = [re.sub(r" \(.*?\)", "", name).lower() for name in cells[1].split(", ")]
        listed[entity] = tuple(
            tuple(one.replace(" ", "_").replace("-", "_") for one in name.split(" or "))
            for name in names
        )
    assert listed == dict(REQUIRED)
    for entity, facts in REQUIRED.items():
        assert {name for names in facts for name in names} <= set(ENTITIES[entity])
