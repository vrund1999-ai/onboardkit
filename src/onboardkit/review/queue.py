"""Everything that waits for a person, what matters most first (E26-S1).

A file with no approved mapping comes first: none of its rows reach the model until someone
decides. Then the person pairs nobody has decided on, the ones naming the most money first.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import Connection, Engine, func, select

from onboardkit.ingest.submit import find_firm
from onboardkit.mapping import store as mapping_store
from onboardkit.matching.decide import waiting
from onboardkit.matching.mentions import mentions
from onboardkit.matching.rules import key
from onboardkit.matching.store import Pair
from onboardkit.model import tables as t

DEFAULT_LIMIT = 20
NEEDS_MAPPING = ("proposed", "unmapped", "rejected", "withdrawn")


@dataclass(frozen=True)
class FileItem:
    submission_id: int
    path: str
    state: str  # "proposed", "unmapped", "rejected" or "withdrawn"
    rows: int


@dataclass(frozen=True)
class PairItem:
    pair: Pair
    at_stake: Decimal  # in the accounts either record names


@dataclass(frozen=True)
class Queue:
    files: tuple[FileItem, ...]
    pairs: tuple[PairItem, ...]  # the first of them
    total_pairs: int
    matched_submission: int | None  # whose pairs these are


def _files(engine: Engine, firm: str) -> list[FileItem]:
    """The unmapped or unapproved files of the firm's latest submission."""
    s, f, r = t.submission.c, t.submission_file.c, t.source_record.c
    with engine.connect() as connection:
        firm_id = find_firm(connection, firm)
        latest = connection.execute(
            select(func.max(s.id)).where(s.firm_id == firm_id)
        ).scalar_one_or_none()
        if latest is None:
            return []
        counted = dict(
            connection.execute(
                select(f.path, func.count(r.id))
                .join_from(t.submission_file, t.source_record, r.submission_file_id == f.id)
                .where(f.firm_id == firm_id, f.submission_id == latest)
                .group_by(f.path)
            ).all()
        )
    found = [
        FileItem(latest, m.path, m.state, counted.get(m.path, 0))
        for m in mapping_store.overview(engine, firm, latest)
        if m.state in NEEDS_MAPPING
    ]
    return sorted(found, key=lambda item: (-item.rows, item.path))


def _balances(connection: Connection, firm_id: int) -> dict[str, Decimal]:
    """Account number to the largest balance any source states for it."""
    a, b = t.account.c, t.balance.c
    return dict(
        connection.execute(
            select(a.account_number, func.max(b.amount))
            .join_from(t.account, t.balance, b.account_id == a.id)
            .where(a.firm_id == firm_id, b.amount.is_not(None))
            .group_by(a.account_number)
        ).all()
    )


def _matched(engine: Engine, firm: str) -> int | None:
    s, c = t.submission.c, t.match_candidate.c
    with engine.connect() as connection:
        firm_id = find_firm(connection, firm)
        return connection.execute(
            select(func.max(s.id)).where(
                s.firm_id == firm_id,
                s.id.in_(select(c.submission_id).where(c.firm_id == firm_id)),
            )
        ).scalar_one_or_none()


def review_queue(engine: Engine, firm: str, limit: int = DEFAULT_LIMIT) -> Queue:
    files = tuple(_files(engine, firm))
    number = _matched(engine, firm)
    if number is None:
        return Queue(files, (), 0, None)
    # Household decisions change nothing in the model, so they are not asked for.
    pairs = waiting(engine, firm, number, "person").pairs
    with engine.connect() as connection:
        firm_id = find_firm(connection, firm)
        balances = _balances(connection, firm_id)
        named = {
            key(m): {str(a.value) for a in m.accounts} for m in mentions(connection, firm, number)
        }

    def stake(pair: Pair) -> Decimal:
        accounts = named[pair.left.key] | named[pair.right.key]
        return sum((balances.get(n, Decimal(0)) for n in accounts), Decimal(0))

    ranked = sorted(
        (PairItem(pair, stake(pair)) for pair in pairs),
        key=lambda item: (-item.at_stake, -item.pair.confidence, item.pair.number),
    )
    return Queue(files, tuple(ranked[:limit]), len(ranked), number)
