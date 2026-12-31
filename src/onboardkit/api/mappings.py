"""Reviewing a file's mapping over HTTP (E29-S3)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter
from sqlalchemy import Engine

from onboardkit.api.matches import Body, By, Named
from onboardkit.mapping import store
from onboardkit.mapping.document import describe
from onboardkit.mapping.suggest import suggest_submission


class OfFile(By):
    file: str


class Proposal(OfFile):
    layout: Named
    columns: dict[str, str | None]  # each header to the column it stands for, or null


def routes(engine: Engine) -> APIRouter:
    router = APIRouter(prefix="/firms/{firm}/submissions/{submission}")

    @router.get("/mappings")
    def overview(firm: str, submission: int) -> Any:
        return store.overview(engine, firm, submission)

    @router.get("/mapping")
    def one(firm: str, submission: int, file: str) -> Any:
        return describe(engine, firm, submission, file)

    @router.post("/mappings/suggest")
    def suggest(firm: str, submission: int, body: Body) -> Any:
        return suggest_submission(engine, firm, submission)

    @router.post("/mapping/set")
    def propose(firm: str, submission: int, body: Proposal) -> Any:
        entries = [store.Entry(header, to) for header, to in body.columns.items()]
        store.propose(
            engine, firm, submission, body.file, body.layout, entries, who=body.by, why=body.why
        )
        return describe(engine, firm, submission, body.file)

    @router.post("/mapping/approve")
    def approve(firm: str, submission: int, body: OfFile) -> Any:
        roles = store.approve(engine, firm, submission, body.file, who=body.by, why=body.why)
        return {"rows": roles}

    @router.post("/mapping/reject")
    def reject(firm: str, submission: int, body: OfFile) -> Any:
        store.reject(engine, firm, submission, body.file, who=body.by, why=body.why)
        return {"rejected": body.file}

    @router.post("/mapping/withdraw")
    def withdraw(firm: str, submission: int, body: OfFile) -> Any:
        rebuilt = store.withdraw(engine, firm, submission, body.file, body.by, body.why)
        return {"withdrawn": body.file, "model_rebuilt": rebuilt}

    return router
