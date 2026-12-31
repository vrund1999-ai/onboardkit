"""Read and set a firm's thresholds (E22-S3)."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from sqlalchemy import Connection, Engine, select
from sqlalchemy.dialects.postgresql import insert

from onboardkit.ingest.files import SubmissionError
from onboardkit.ingest.submit import find_firm
from onboardkit.model import log
from onboardkit.model import tables as t

OFF = "off"


@dataclass(frozen=True)
class Thresholds:
    mapping: Decimal | None = None
    merge: Decimal | None = None


def of_firm(connection: Connection, firm_id: int) -> Thresholds:
    s = t.firm_setting.c
    query = select(s.mapping_threshold, s.merge_threshold).where(s.firm_id == firm_id)
    found = connection.execute(query).one_or_none()
    return Thresholds(*found) if found else Thresholds()


def _value(option: str, text: str | None, current: Decimal | None) -> Decimal | None:
    if text is None:
        return current
    if text.strip().lower() == OFF:
        return None
    try:
        value = Decimal(text.strip())
        if not 0 <= value <= 1 or value != value.quantize(Decimal("0.01")):
            raise InvalidOperation
    except InvalidOperation:
        raise SubmissionError(
            f"{option} takes a number from 0 to 1 with at most two decimals, or {OFF}; not {text!r}"
        ) from None
    return value.quantize(Decimal("0.01"))


def change(
    engine: Engine,
    firm: str,
    mapping: str | None = None,
    merge: str | None = None,
    who: str | None = None,
    why: str | None = None,
) -> Thresholds:
    """Set the thresholds given, keep the others, and return what now holds."""
    with engine.begin() as connection:
        firm_id = find_firm(connection, firm)
        connection.execute(
            select(t.firm.c.id).where(t.firm.c.id == firm_id).with_for_update(key_share=True)
        )
        current = of_firm(connection, firm_id)
        new = Thresholds(
            _value("--mapping", mapping, current.mapping),
            _value("--merge", merge, current.merge),
        )
        if new.merge is not None and (new.mapping is None or new.merge < new.mapping):
            raise SubmissionError(
                "a merge threshold needs a mapping threshold that is not higher than it"
            )
        values = {"mapping_threshold": new.mapping, "merge_threshold": new.merge}
        connection.execute(
            insert(t.firm_setting)
            .values(firm_id=firm_id, **values)
            .on_conflict_do_update(constraint="uq_firm_setting_firm", set_=values)
        )
        if new != current:
            subject = f"thresholds: {_said(new)}"
            log.record(
                connection, firm_id, "thresholds set", [(subject, None, _said(current))], who, why
            )
    return new


def _said(thresholds: Thresholds) -> str:
    return f"mapping {thresholds.mapping or OFF}, merge {thresholds.merge or OFF}"


def shown(engine: Engine, firm: str) -> Thresholds:
    with engine.connect() as connection:
        return of_firm(connection, find_firm(connection, firm))
