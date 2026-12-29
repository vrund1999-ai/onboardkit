"""Group mentions through their matches, and match a firm's mentions from start to end."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass

from onboardkit.matching.mentions import NO_NAME, UNREADABLE_NAME, Mention
from onboardkit.matching.rules import (
    Candidate,
    Context,
    Home,
    Key,
    compare_homes,
    compare_people,
    key,
    names_together,
    pairs_sharing,
    shared_things,
)


def group(
    keys: Iterable[Key], candidates: Sequence[Candidate], conflicts: Callable[[Key, Key], bool]
) -> list[tuple[Key, ...]]:
    """Join matched mentions, the surest first.

    Two groups are not joined when any member of one has strong evidence against any member of
    the other, so a doubtful middle record cannot bring two different people together.
    """
    members: dict[Key, list[Key]] = {k: [k] for k in keys}
    home: dict[Key, Key] = {k: k for k in members}
    matches = sorted(
        (c for c in candidates if c.verdict == "match"),
        key=lambda c: (-c.confidence, c.left, c.right),
    )
    for candidate in matches:
        a, b = home[candidate.left], home[candidate.right]
        if a == b or any(conflicts(x, y) for x in members[a] for y in members[b]):
            continue
        for moved in members.pop(b):
            members[a].append(moved)
            home[moved] = a
    return sorted(tuple(sorted(found)) for found in members.values())


@dataclass(frozen=True)
class Matches:
    candidates: tuple[Candidate, ...]  # every pair compared, people then households
    people: tuple[tuple[Key, ...], ...]  # groups; a mention matched to none is a group of one
    households: tuple[tuple[Key, ...], ...]


def _by_row(groups: Sequence[tuple[Key, ...]]) -> dict[int, frozenset[int]]:
    """Source record to the groups named on its row."""
    found: dict[int, set[int]] = defaultdict(set)
    for number, members in enumerate(groups):
        for record_id, _ in members:
            found[record_id].add(number)
    return {record_id: frozenset(numbers) for record_id, numbers in found.items()}


def match(mentions: Sequence[Mention]) -> Matches:
    """Compare and group a submission's mentions. A mention without a name is left alone."""
    ordered = sorted(mentions, key=key)
    people = {
        key(m): m
        for m in ordered
        if m.kind == "person" and not {NO_NAME, UNREADABLE_NAME} & set(m.flags)
    }
    homes = {key(m): m for m in ordered if m.kind == "household"}
    together = names_together(people.values())
    person_pairs = pairs_sharing({k: shared_things(m) for k, m in people.items()})
    home_pairs = pairs_sharing({k: shared_things(m) for k, m in homes.items()})

    # People and households help each other: book rows of one block share a household, and
    # households share members. So people are matched, then households, then people again.
    rows_of_home: dict[int, frozenset[str]] = {}
    for record_id, _ in homes:
        cell = homes[record_id, "household"].facts.get("name")
        if cell and homes[record_id, "household"].source == "book_of_business":
            rows_of_home[record_id] = frozenset({f"block:{cell.record_id}"})
    for _ in range(2):
        context = Context(together, rows_of_home)
        compared = [compare_people(people[a], people[b], context) for a, b in person_pairs]

        def apart(a: Key, b: Key, context: Context = context) -> bool:
            return compare_people(people[a], people[b], context).conflicting

        person_groups = group(people, compared, apart)
        members = _by_row(person_groups)
        addresses: dict[int, set[str]] = defaultdict(set)
        for (record_id, _), mention in people.items():
            addresses[record_id] |= {t for t in shared_things(mention) if t.startswith("address:")}
        # The people of a household block stand for the whole block.
        for record_id, cells in rows_of_home.items():
            for mark in cells:
                if mark.startswith("block:"):
                    addresses[record_id] |= addresses.get(int(mark[6:]), set())
        with_members = {
            k: Home(m, members.get(m.record_id, frozenset()), frozenset(addresses[m.record_id]))
            for k, m in homes.items()
        }
        all_pairs = sorted(
            set(home_pairs)
            | set(pairs_sharing({k: {str(n) for n in h.members} for k, h in with_members.items()}))
        )
        home_compared = [compare_homes(with_members[a], with_members[b]) for a, b in all_pairs]
        home_groups = group(homes, home_compared, lambda a, b: False)
        for number, found in enumerate(home_groups):
            for record_id, _ in found:
                rows_of_home[record_id] = frozenset(
                    {c for c in rows_of_home.get(record_id, ()) if c.startswith("block:")}
                    | {f"home:{number}"}
                )
    return Matches((*compared, *home_compared), tuple(person_groups), tuple(home_groups))
