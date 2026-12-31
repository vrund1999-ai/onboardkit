"""One programmatic way to the queue, the evidence and the record (E29-S1).

There is no authentication (M6), so it is for this machine only.
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from fastapi import FastAPI, Query, Request
from fastapi.responses import JSONResponse
from sqlalchemy import Engine
from starlette.middleware.trustedhost import TrustedHostMiddleware

from onboardkit.api import mappings, matches
from onboardkit.assist.errors import ServiceError
from onboardkit.assist.record import MissingRecordingError
from onboardkit.ingest.files import SubmissionError
from onboardkit.ingest.submit import list_firms
from onboardkit.lineage.values import trace_value
from onboardkit.matching.decide import decisions, waiting
from onboardkit.matching.store import listed
from onboardkit.model.log import history
from onboardkit.review.behind import decisions_behind
from onboardkit.review.conflicts import conflicts
from onboardkit.review.evidence import show
from onboardkit.review.patterns import patterns
from onboardkit.review.progress import progress
from onboardkit.review.queue import DEFAULT_LIMIT, review_queue

# A page in a browser cannot reach the server under a name of its own.
HOSTS = ["127.0.0.1", "localhost", "testserver"]
Kind = Literal["person", "household"]


def create_app(engine: Engine) -> FastAPI:
    app = FastAPI(title="onboardkit", summary="Review and audit of one firm's onboarding.")
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=HOSTS)

    @app.exception_handler(SubmissionError)
    def refused(_: Request, error: SubmissionError) -> JSONResponse:
        return JSONResponse({"error": str(error)}, status_code=400)

    @app.exception_handler(ServiceError)
    @app.exception_handler(MissingRecordingError)
    def unavailable(_: Request, error: Exception) -> JSONResponse:
        return JSONResponse({"error": str(error)}, status_code=503)

    @app.get("/firms")
    def firms() -> Any:
        return [{"name": name, "submissions": count} for name, count in list_firms(engine)]

    @app.get("/firms/{firm}/queue")
    def queue(firm: str, limit: Annotated[int, Query(ge=1)] = DEFAULT_LIMIT) -> Any:
        return review_queue(engine, firm, limit)

    @app.get("/firms/{firm}/pairs")
    def pairs(
        firm: str,
        submission: int | None = None,
        kind: Kind | None = None,
        only_waiting: Annotated[bool, Query(alias="waiting")] = False,
    ) -> Any:
        read = waiting if only_waiting else listed
        return read(engine, firm, submission, kind=kind)

    @app.get("/firms/{firm}/pairs/{number}")
    def pair(firm: str, number: int) -> Any:
        return show(engine, firm, number)

    @app.get("/firms/{firm}/patterns")
    def rules(firm: str, submission: int | None = None) -> Any:
        return patterns(engine, firm, submission)

    @app.get("/firms/{firm}/conflicts")
    def disagreements(firm: str) -> Any:
        return conflicts(engine, firm)

    @app.get("/firms/{firm}/decisions")
    def decided(firm: str, submission: int | None = None) -> Any:
        return decisions(engine, firm, submission)

    @app.get("/firms/{firm}/history")
    def record(firm: str, about: str | None = None) -> Any:
        return history(engine, firm, about)

    @app.get("/firms/{firm}/progress")
    def state(firm: str) -> Any:
        return progress(engine, firm)

    @app.get("/firms/{firm}/trace/{kind}/{key}")
    def traced(firm: str, kind: str, key: str, fact: str | None = None) -> Any:
        found = trace_value(engine, firm, kind, key, fact)
        behind = decisions_behind(engine, firm, found)
        return {"kind": found.kind, "origins": found.origins, "decisions": behind}

    app.include_router(matches.routes(engine))
    app.include_router(mappings.routes(engine))
    return app
