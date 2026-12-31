"""How well a firm's sources agree, now and for each earlier submission (E34-S2).

The model only holds the latest build, so each build leaves its figures behind.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from sqlalchemy import Connection, Engine, func, select
from sqlalchemy.dialects.postgresql import insert

from onboardkit.ingest.submit import find_firm
from onboardkit.model import tables as t
from onboardkit.reconcile.find import (
    DIFFERS,
    MISSING,
    STALE,
    Finding,
    delivered_sources,
    find_in,
)
from onboardkit.reconcile.rules import order_of


@dataclass(frozen=True)
class Health:
    submission_id: int
    order: tuple[str, ...]
    accounts: int
    agreeing: int  # accounts with nothing material against them
    # for each delivered source, in the order of belief: lacks, differs, rounding, stale
    sources: list[dict[str, Any]]


def summarize(
    findings: Sequence[Finding], delivered: frozenset[str], order: Sequence[str], accounts: int
) -> tuple[int, list[dict[str, Any]]]:
    """(accounts that agree, what stands against each source)."""
    # An account only the book lists is not one of the model's, so it takes none away.
    # People and households that are missing are listed, not counted against an account.
    findings = [f for f in findings if f.field not in ("person", "household")]
    doubted = {f.account_number for f in findings if f.material and f.kind != STALE}
    sources = [
        {
            "source": source,
            "lacks": sum(f.kind == MISSING and f.source == source for f in findings),
            "differs": sum(
                f.kind == DIFFERS and f.source == source and f.material for f in findings
            ),
            "rounding": sum(f.source == source and not f.material for f in findings),
            "stale": sum(f.kind == STALE and f.source == source for f in findings),
        }
        for source in order
        if source in delivered
    ]
    return accounts - len(doubted), sources


def measure(connection: Connection, firm_id: int, submission_id: int) -> None:
    """Keep the figures of the model as it now is, replacing any kept for this submission."""
    a = t.account.c
    accounts = connection.execute(
        select(func.count()).select_from(t.account).where(a.firm_id == firm_id)
    ).scalar_one()
    order = order_of(connection, firm_id)
    agreeing, sources = summarize(
        find_in(connection, firm_id, submission_id),
        delivered_sources(connection, firm_id, submission_id),
        order,
        accounts,
    )
    values = {
        "source_order": ",".join(order),
        "accounts": accounts,
        "agreeing": agreeing,
        "sources": sources,
    }
    connection.execute(
        insert(t.source_health)
        .values(firm_id=firm_id, submission_id=submission_id, **values)
        .on_conflict_do_update(
            constraint="uq_source_health_submission", set_={**values, "measured_at": func.now()}
        )
    )


def measure_current(connection: Connection, firm_id: int) -> None:
    """Measure the model as built, if the firm has one."""
    s = t.submission.c
    built = connection.execute(
        select(s.id).where(s.firm_id == firm_id, s.in_model)
    ).scalar_one_or_none()
    if built is not None:
        measure(connection, firm_id, built)


def trend(engine: Engine, firm: str) -> list[Health]:
    """The figures of each submission the model was built from, the oldest submission first."""
    h = t.source_health.c
    with engine.connect() as connection:
        firm_id = find_firm(connection, firm)
        query = select(t.source_health).where(h.firm_id == firm_id).order_by(h.submission_id)
        return [
            Health(
                row.submission_id,
                tuple(row.source_order.split(",")),
                row.accounts,
                row.agreeing,
                row.sources,
            )
            for row in connection.execute(query)
        ]
