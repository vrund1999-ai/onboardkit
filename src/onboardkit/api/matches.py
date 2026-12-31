"""Decisions on matches over HTTP (E29-S2). Each one names its reviewer."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import Engine

from onboardkit.matching.decide import (
    decide,
    decide_by_hand,
    undo,
    undo_by_hand,
)
from onboardkit.review.conflicts import confirm
from onboardkit.review.patterns import decide_all, select
from onboardkit.review.split import split
from onboardkit.standardize.apply import rebuild

Named = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Numbers = Annotated[list[int], Field(min_length=1)]
Decision = Literal["approved", "rejected"]


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid")  # a misspelt field is not silently dropped


class By(Body):
    by: Named  # the reviewer; never guessed
    why: str | None = None


class ByNumber(By):
    numbers: Numbers
    decision: Decision


class TwoMentions(By):
    left: str
    right: str
    submission: int | None = None


class ByHand(TwoMentions):
    decision: Decision


class Undo(By):
    numbers: Numbers


class Bulk(By):
    decision: Decision
    go: bool = False  # without it, only what would be decided is shown
    submission: int | None = None


class Splitting(By):
    mention: str
    submission: int | None = None


class Apply(Body):
    submission: int | None = None


def routes(engine: Engine) -> APIRouter:
    router = APIRouter(prefix="/firms/{firm}")

    @router.post("/pairs/decide")
    def decide_pairs(firm: str, body: ByNumber) -> Any:
        return {"decided": decide(engine, firm, body.numbers, body.decision, body.by, body.why)}

    @router.post("/pairs/undo")
    def undo_pairs(firm: str, body: Undo) -> Any:
        return {"withdrawn": undo(engine, firm, body.numbers, body.by, body.why)}

    @router.post("/decisions")
    def decide_two(firm: str, body: ByHand) -> Any:
        decide_by_hand(
            engine,
            firm,
            body.left,
            body.right,
            body.decision,
            body.submission,
            body.by,
            body.why,
        )
        return {"decided": 1}

    @router.post("/decisions/undo")
    def undo_two(firm: str, body: TwoMentions) -> Any:
        undo_by_hand(engine, firm, body.left, body.right, body.submission, body.by, body.why)
        return {"withdrawn": 1}

    @router.post("/patterns/{rule}")
    def decide_pattern(firm: str, rule: str, body: Bulk) -> Any:
        found = select(engine, firm, rule, body.decision, body.submission)
        decided = (
            decide_all(engine, firm, found, body.decision, body.by, body.why) if body.go else 0
        )
        return {
            "chosen": [p.number for p in found.chosen],
            "held": [p.number for p in found.held],
            "decided": decided,
        }

    @router.post("/split")
    def split_off(firm: str, body: Splitting) -> Any:
        return split(engine, firm, body.mention, body.submission, body.by, body.why)

    @router.post("/conflicts/{number}/confirm")
    def confirm_latest(firm: str, number: int, body: By) -> Any:
        return confirm(engine, firm, number, body.by, body.why)

    @router.post("/apply")
    def apply_decisions(firm: str, body: Apply) -> Any:
        submission, model = rebuild(engine, firm, body.submission)
        applied = model.applied
        return {
            "submission": submission,
            "model": model.counts,
            "contacts_combined": applied.contacts_combined,
            "owners_added": applied.owners_added,
            "approved_not_applied": applied.left,
        }

    return router
