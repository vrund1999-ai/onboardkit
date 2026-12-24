"""Render the concept mapping table in docs/data-model.md from ``model/concept_map.yaml``.

Run from the repository root: ``python scripts/model_mapping.py``. Only the text between the two
``concept-map`` markers is replaced. A test fails when the committed table is stale.
"""

from __future__ import annotations

import sys
from pathlib import Path

from onboardkit.model.concept_map import ConceptMap, load_concept_map

DOCUMENT = Path(__file__).resolve().parent.parent / "docs" / "data-model.md"
START = "<!-- concept-map:start -->"
END = "<!-- concept-map:end -->"


def _label(name: str) -> str:
    return name.replace("_", " ")


def table(concept_map: ConceptMap) -> str:
    lines = ["| Concept | Entity | Fact |", "|---|---|---|"]
    for mapping in concept_map.mappings:
        if mapping.entity and mapping.fact:
            entity, fact = _label(mapping.entity).capitalize(), _label(mapping.fact)
        else:
            entity, fact = "Not carried over", str(mapping.reason)
        lines.append(f"| `{mapping.concept}` | {entity} | {fact} |")
    return "\n".join(lines)


def render(document: str) -> str:
    """``document`` with the table between the markers regenerated."""
    head, start, rest = document.partition(START)
    _, end, tail = rest.partition(END)
    if not start or not end:
        raise ValueError(f"{DOCUMENT.name} needs the markers {START} and {END}")
    return f"{head}{START}\n{table(load_concept_map())}\n{END}{tail}"


def main() -> int:
    text = DOCUMENT.read_bytes().decode("utf-8").replace("\r\n", "\n")
    DOCUMENT.write_text(render(text), encoding="utf-8", newline="\n")
    print(f"wrote {DOCUMENT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
