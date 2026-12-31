"""What the household summary says, read from the model (E36-S1, E36-S2).

Nothing here depends on database ids or on when it is read, so the same model gives the same
content after a rebuild.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy import Engine, select

from onboardkit.ingest.submit import find_firm
from onboardkit.model import tables as t
from onboardkit.reconcile.find import MISSING, STALE, Finding, latest_built
from onboardkit.reconcile.rules import order_of
from onboardkit.reconcile.sheets import CLOSED
from onboardkit.reconcile.work import HIGH, Item, worklist
from onboardkit.review.progress import progress


@dataclass(frozen=True)
class Member:
    name: str
    role: str


@dataclass(frozen=True)
class Account:
    number: str
    type: str
    status: str
    owners: tuple[str, ...]
    balance: Decimal | None  # from the source first believed that states one
    source: str  # that source; empty without a balance
    as_of: date | None


@dataclass(frozen=True)
class Concern:
    """A high-severity exception still open, in words."""

    account: str
    said: str


@dataclass(frozen=True)
class Household:
    name: str
    advisor: str
    members: tuple[Member, ...]
    accounts: tuple[Account, ...]  # open ones, by number
    closed: tuple[Account, ...]
    concerns: tuple[Concern, ...] = ()

    @property
    def total(self) -> Decimal:
        return total(self.accounts)

    @property
    def without_balance(self) -> tuple[str, ...]:
        return tuple(a.number for a in self.accounts if a.balance is None)


@dataclass(frozen=True)
class Summary:
    firm: str
    households: tuple[Household, ...]
    unassigned: Household  # accounts no household's member is linked to
    submission: int = 0  # the latest one, whose review ``pending`` is about
    pending: tuple[str, ...] = ()  # what still waits; empty when the review is complete

    @property
    def total(self) -> Decimal:
        return sum((h.total for h in (*self.households, self.unassigned)), Decimal(0))


def total(accounts: tuple[Account, ...]) -> Decimal:
    return sum((a.balance for a in accounts if a.balance is not None), Decimal(0))


def _full_name(*parts: str | None) -> str:
    return " ".join(part for part in parts if part)


def _source(kind: str) -> str:
    return {"custodian": "the custodian", "crm": "the CRM"}.get(kind, "the book of business")


def described(finding: Finding) -> str:
    """One exception as a sentence an advisor can read."""
    source, believed = _source(finding.source), _source(finding.believed)
    if finding.kind == MISSING:
        return f"Not found in {source}; {believed} has it"
    if finding.kind == STALE:
        return f"Only {source} still lists it"
    ours, theirs = finding.believed_value, finding.value
    if finding.field == "balance":
        ours, theirs = f"{Decimal(ours):,.2f}", f"{Decimal(theirs):,.2f}"
    ours_said, theirs_said = ours.replace("_", " "), theirs.replace("_", " ")
    return (
        f"{finding.field.capitalize()} differs: {believed} says {ours_said}, "
        f"{source} says {theirs_said}"
    )


def _concerns(items: list[Item]) -> dict[str, list[Concern]]:
    """The open high-severity exceptions, by account number."""
    found: dict[str, list[Concern]] = defaultdict(list)
    for item in items:
        if item.severity == HIGH and item.status == "open":
            number = item.finding.account_number
            found[number].append(Concern(number, described(item.finding)))
    return found


def _household(
    name: str,
    advisor: str,
    members: list[Member],
    accounts: list[Account],
    concerns: dict[str, list[Concern]],
) -> Household:
    accounts = sorted(accounts, key=lambda a: a.number)
    return Household(
        name,
        advisor,
        tuple(sorted(members, key=lambda m: (m.name.casefold(), m.role))),
        tuple(a for a in accounts if a.status != CLOSED),
        tuple(a for a in accounts if a.status == CLOSED),
        tuple(concern for a in accounts for concern in concerns.get(a.number, ())),
    )


def summarize(engine: Engine, firm: str) -> Summary:
    h, c, a, o = t.household.c, t.client.c, t.account.c, t.account_owner.c
    b, s = t.balance.c, t.source_system.c
    review = progress(engine, firm)
    concerns = _concerns(worklist(engine, firm))
    with engine.connect() as connection:
        firm_id = find_firm(connection, firm)
        latest_built(connection, firm_id, firm)  # refuses a firm with no model
        name = connection.execute(select(t.firm.c.name).where(t.firm.c.id == firm_id)).scalar_one()
        rank = {kind: place for place, kind in enumerate(order_of(connection, firm_id))}

        clients = {
            row.id: row for row in connection.execute(select(t.client).where(c.firm_id == firm_id))
        }
        owners: dict[int, list[int]] = defaultdict(list)
        for row in connection.execute(
            select(o.account_id, o.client_id).where(o.firm_id == firm_id)
        ):
            owners[row.account_id].append(row.client_id)

        stated: dict[int, list[tuple[int, str, Decimal, date | None]]] = defaultdict(list)
        query = (
            select(b.account_id, b.amount, b.as_of_date, s.kind)
            .join(t.source_system, s.id == b.source_system_id)
            .where(b.firm_id == firm_id, b.amount.is_not(None))
        )
        for said in connection.execute(query):
            stated[said.account_id].append(
                (rank[said.kind], said.kind, said.amount, said.as_of_date)
            )

        households = {
            row.id: row
            for row in connection.execute(select(t.household).where(h.firm_id == firm_id))
        }
        held: dict[int | None, list[Account]] = defaultdict(list)
        for entry in connection.execute(select(t.account).where(a.firm_id == firm_id)):
            people = [clients[i] for i in owners.get(entry.id, ())]
            # An account whose owners are in two households is listed once, so it counts once.
            homes = sorted(
                (p for p in people if p.household_id is not None),
                key=lambda p: ((households[p.household_id].name or "").casefold(), p.household_id),
            )
            found = stated.get(entry.id)
            _, source, amount, as_of = (
                min(found, key=lambda f: (f[0], f[2])) if found else (0, "", None, None)
            )
            held[homes[0].household_id if homes else None].append(
                Account(
                    entry.account_number or "",
                    entry.type or "",
                    entry.status or "",
                    tuple(sorted(_full_name(p.first_name, p.last_name, p.suffix) for p in people)),
                    amount,
                    source,
                    as_of,
                )
            )

    members: dict[int, list[Member]] = defaultdict(list)
    for person in clients.values():
        if person.household_id is not None:
            members[person.household_id].append(
                Member(
                    _full_name(person.first_name, person.last_name, person.suffix),
                    person.household_role or "",
                )
            )
    found_households = [
        _household(
            row.name or "Unnamed household", row.advisor or "", members[i], held[i], concerns
        )
        for i, row in households.items()
    ]
    found_households.sort(key=lambda x: (x.name.casefold(), x.advisor, [m.name for m in x.members]))
    return Summary(
        name,
        tuple(found_households),
        _household("No household", "", [], held[None], concerns),
        review.submission_id,
        review.blockers,
    )
