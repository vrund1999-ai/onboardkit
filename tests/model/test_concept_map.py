"""Guard: the concept map, the concept catalogue, the model and the document agree."""

import importlib.util
import re
from pathlib import Path
from types import ModuleType

import pytest
from pydantic import ValidationError

from onboardkit.datagen.sources.concepts import load_concepts
from onboardkit.model.concept_map import ConceptMap, ConceptMapping, load_concept_map
from onboardkit.model.entities import ENTITIES, has_fact

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "model_mapping.py"
DOCUMENT = ROOT / "docs" / "data-model.md"


def load_script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("model_mapping", SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def document() -> str:
    return DOCUMENT.read_bytes().decode("utf-8").replace("\r\n", "\n")


def disagreements(concept_map: ConceptMap, catalogue: set[str]) -> list[str]:
    missing = [f"concept {c} is not mapped" for c in sorted(catalogue - concept_map.concepts())]
    unknown = [f"unknown concept {c} is mapped" for c in sorted(concept_map.concepts() - catalogue)]
    return missing + unknown


def test_every_concept_is_mapped_exactly_once() -> None:
    assert disagreements(load_concept_map(), load_concepts().ids()) == []


def test_a_missing_or_unknown_concept_is_named() -> None:
    mappings = load_concept_map().mappings
    shorter = ConceptMap(mappings=mappings[1:])
    assert disagreements(shorter, load_concepts().ids()) == [
        f"concept {mappings[0].concept} is not mapped"
    ]
    extra = ConceptMapping(concept="person.shoe_size", carried=False, reason="not kept")
    assert disagreements(ConceptMap(mappings=(*mappings, extra)), load_concepts().ids()) == [
        "unknown concept person.shoe_size is mapped"
    ]
    with pytest.raises(KeyError, match=r"person\.shoe_size"):
        load_concept_map().for_concept("person.shoe_size")


def test_every_entry_lands_in_the_model_or_says_why_not() -> None:
    for mapping in load_concept_map().mappings:
        if mapping.carried:
            assert has_fact(str(mapping.entity), str(mapping.fact)), mapping.concept
        else:
            assert mapping.reason, mapping.concept


@pytest.mark.parametrize(
    "entry",
    [
        {"concept": "a.b", "entity": "client", "fact": "shoe_size"},
        {"concept": "a.b", "entity": "pet", "fact": "name"},
        {"concept": "a.b"},
        {"concept": "a.b", "carried": False},
        {"concept": "a.b", "carried": False, "reason": " "},
        {"concept": "a.b", "carried": False, "reason": "x", "entity": "firm"},
    ],
)
def test_bad_entries_are_rejected(entry: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        ConceptMapping.model_validate(entry)


def test_a_concept_mapped_twice_is_rejected() -> None:
    entry = {"concept": "a.b", "entity": "firm", "fact": "name"}
    with pytest.raises(ValidationError, match="more than once"):
        ConceptMap.model_validate({"mappings": [entry, entry]})


def test_document_entities_match_the_model() -> None:
    glance = document().split("## Entities at a glance")[1].split("## Required")[0]
    names = re.findall(r"^\| \*\*([A-Za-z ]+)\*\* \|", glance, re.M)
    assert [n.lower().replace(" ", "_") for n in names] == list(ENTITIES)


def test_committed_table_is_up_to_date() -> None:
    assert load_script().render(document()) == document(), "run `python scripts/model_mapping.py`"


def test_rendering_is_stable() -> None:
    module = load_script()
    once = module.render(document())
    assert module.render(once) == once


def test_a_document_without_markers_is_refused() -> None:
    with pytest.raises(ValueError, match="markers"):
        load_script().render("# nothing here\n")
