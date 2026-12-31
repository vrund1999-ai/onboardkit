"""Whom a firm believes when its sources disagree (E34-S1)."""

from __future__ import annotations

from sqlalchemy import Connection, Engine, select
from sqlalchemy.dialects.postgresql import insert

from onboardkit.ingest.files import SubmissionError
from onboardkit.ingest.submit import find_firm
from onboardkit.model import log
from onboardkit.model import tables as t

# The roadmap's default for money data, first to last.
DEFAULT = ("custodian", "crm", "book_of_business")


def order_of(connection: Connection, firm_id: int) -> tuple[str, ...]:
    s = t.firm_setting.c
    query = select(s.source_order).where(s.firm_id == firm_id)
    found = connection.execute(query).scalar_one_or_none()
    return tuple(found.split(",")) if found else DEFAULT


def parse(text: str) -> tuple[str, ...]:
    """An order as typed: every source once, or ``default``."""
    if text.strip().lower() == "default":
        return DEFAULT
    order = tuple(part.strip().lower() for part in text.split(","))
    if sorted(order) != sorted(DEFAULT):
        raise SubmissionError(
            f"the order names each of {', '.join(DEFAULT)} once, or is default; not {text!r}"
        )
    return order


def change(
    engine: Engine, firm: str, text: str, who: str | None = None, why: str | None = None
) -> tuple[str, ...]:
    """Set whom the firm believes, record the change, and return the order that now holds."""
    order = parse(text)
    with engine.begin() as connection:
        firm_id = find_firm(connection, firm)
        connection.execute(
            select(t.firm.c.id).where(t.firm.c.id == firm_id).with_for_update(key_share=True)
        )
        current = order_of(connection, firm_id)
        values = {"source_order": None if order == DEFAULT else ",".join(order)}
        connection.execute(
            insert(t.firm_setting)
            .values(firm_id=firm_id, **values)
            .on_conflict_do_update(constraint="uq_firm_setting_firm", set_=values)
        )
        if order != current:
            subject = f"source order: {', '.join(order)}"
            log.record(
                connection,
                firm_id,
                "source order set",
                [(subject, None, ", ".join(current))],
                who,
                why,
            )
    return order


def shown(engine: Engine, firm: str) -> tuple[str, ...]:
    with engine.connect() as connection:
        return order_of(connection, find_firm(connection, firm))
