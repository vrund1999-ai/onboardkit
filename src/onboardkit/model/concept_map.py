"""Where each concept of the catalogue lands in the common data model."""

from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

from onboardkit.model.entities import has_fact

CONCEPT_MAP_PATH = Path(__file__).with_name("concept_map.yaml")


class ConceptMapping(BaseModel):
    """One concept: either an entity and fact, or not carried over with a reason."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    concept: str = Field(min_length=1)
    entity: str | None = None
    fact: str | None = None
    carried: bool = True
    reason: str | None = None

    @model_validator(mode="after")
    def _lands_or_explains(self) -> ConceptMapping:
        if not self.carried:
            if self.entity or self.fact:
                raise ValueError(f"{self.concept}: not carried over, so it has no entity or fact")
            if not (self.reason or "").strip():
                raise ValueError(f"{self.concept}: not carried over, so it needs a reason")
        elif not (self.entity and self.fact and has_fact(self.entity, self.fact)):
            raise ValueError(
                f"{self.concept}: the model has no fact {self.entity}.{self.fact} (see entities.py)"
            )
        return self


class ConceptMap(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    mappings: tuple[ConceptMapping, ...]

    @model_validator(mode="after")
    def _one_entry_per_concept(self) -> ConceptMap:
        seen = [m.concept for m in self.mappings]
        duplicates = sorted({c for c in seen if seen.count(c) > 1})
        if duplicates:
            raise ValueError(f"concepts mapped more than once: {duplicates}")
        return self

    def concepts(self) -> set[str]:
        return {m.concept for m in self.mappings}

    def for_concept(self, concept: str) -> ConceptMapping:
        for mapping in self.mappings:
            if mapping.concept == concept:
                return mapping
        raise KeyError(f"concept {concept!r} is not mapped; add it to {CONCEPT_MAP_PATH.name}")


def load_concept_map(path: Path = CONCEPT_MAP_PATH) -> ConceptMap:
    with path.open(encoding="utf-8") as handle:
        return ConceptMap.model_validate(yaml.safe_load(handle))
