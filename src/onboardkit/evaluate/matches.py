"""Count the pairs of rows matching found, missed and wrongly matched (E20-S3).

A pair is two rows that speak of one person or household by the answer key. It is found when
matching put the mentions of that one on both rows in one group. A pair of rows grouped for two
different ones is wrongly matched. A pair is as hard as its harder row; a row whose name is
written on another row (filled down, or a contact's own) is at least as hard as that one.

The key lists an account's owners for a row of the book, not the adults its household text
names, so an adult's true person is taken from the members of the row's household by first name.
An adult whose name fits no one member is not judged, and is counted as such.

Two reasons for a miss are told apart, because the rules leave them alone on purpose: a row whose
name cannot be read, and a first name written as an initial, which is for judgment (E21).
"""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from dataclasses import dataclass
from itertools import combinations
from pathlib import Path

from sqlalchemy import Engine, select

from onboardkit.datagen.answer_keys.writer import read_table
from onboardkit.evaluate.answers import AnswerKey, Place, read_answer_key
from onboardkit.evaluate.check import require_exports_of
from onboardkit.ingest.submit import firm_and_submission, latest_matched
from onboardkit.lineage.rows import place
from onboardkit.matching.mentions import NO_NAME, UNREADABLE_NAME, Mention, mentions
from onboardkit.matching.names import Like, compare, plain
from onboardkit.matching.rules import Key, key
from onboardkit.model import tables as t

LEVELS = ("easy", "moderate", "hard")


@dataclass
class Level:
    expected: int = 0
    found: int = 0
    wrong: int = 0
    nameless: int = 0  # missed: a row's name cannot be read
    initial: int = 0  # missed: a row writes the first name as an initial

    @property
    def missed(self) -> int:
        return self.expected - self.found


@dataclass
class Made:
    """The rules' grouped matches of one confidence: what a threshold lets through."""

    pairs: int = 0
    wrong: int = 0
    unjudged: int = 0


@dataclass(frozen=True)
class KindScores:
    levels: dict[str, Level]
    unjudged: int
    wrong_pairs: tuple[str, ...]
    by_confidence: dict[str, Made]  # "0.95" to its counts, surest first


@dataclass(frozen=True)
class MatchScores:
    firm: str
    submission_id: int
    kinds: dict[str, KindScores]  # person, household


def at_or_above(by_confidence: dict[str, Made]) -> dict[str, Made]:
    """What a threshold of each confidence lets through: its matches and every surer one."""
    total = Made()
    found = {}
    for confidence in sorted(by_confidence, reverse=True):
        counted = by_confidence[confidence]
        total = Made(
            total.pairs + counted.pairs,
            total.wrong + counted.wrong,
            total.unjudged + counted.unjudged,
        )
        found[confidence] = total
    return found


def _why_missed(sides: list[Mention]) -> str:
    """The field of Level a miss is counted in, or "" when the rules had whole names to go on."""
    if any({NO_NAME, UNREADABLE_NAME} & set(m.flags) for m in sides):
        return "nameless"
    said = (m.facts.get("first_name") for m in sides)
    return "initial" if any(f and len(plain(f.value)) == 1 for f in said) else ""


def _truth_of(
    dataset: Path, key_: AnswerKey, found: list[Mention], at: dict[int, Place]
) -> dict[tuple[str, Key], str]:
    """(kind, mention) to the true person or household, where the key can say."""
    firm = json.loads((dataset / "truth" / "firm.json").read_text(encoding="utf-8"))
    first = {p["person_id"]: p["first_name"] for p in firm["people"]}
    members = {h["household_id"]: h["member_ids"] for h in firm["households"]}
    truth: dict[tuple[str, Key], str] = {}
    for mention in found:
        row = key_.rows.get(at[mention.record_id])
        if row is None:
            continue
        person = ""
        if mention.kind == "household":
            person = row.household
        elif mention.slot == "contact":
            person = row.people[0] if row.people else ""
        elif mention.slot.startswith("owner"):
            number = int(mention.slot.split()[1]) - 1
            person = row.people[number] if number < len(row.people) else ""
        elif said := mention.facts.get("first_name"):
            fits: dict[Like, list[str]] = defaultdict(list)
            for member in members.get(row.household, ()):
                fits[compare(said.value, first[member])].append(member)
            best = next(
                (fits[like] for like in (Like.SAME, Like.INITIAL, Like.NEAR) if like in fits), []
            )
            person = best[0] if len(best) == 1 else ""
        if person:
            truth[mention.kind, key(mention)] = person
    return truth


def _difficulties(dataset: Path) -> dict[tuple[str, str, Place], str]:
    return {
        (r["entity_type"], r["truth_id"], (r["file"], r["sheet"], int(r["row_number"]))): r[
            "difficulty"
        ]
        for r in read_table(dataset / "truth" / "entity_matches.csv")
    }


def score_matches(
    engine: Engine, firm: str, dataset: Path, submission_id: int | None = None
) -> MatchScores:
    answers = read_answer_key(dataset)
    c, r = t.match_candidate.c, t.source_record.c
    with engine.connect() as connection:
        if submission_id is None:
            submission_id = latest_matched(connection, firm)
        firm_id = firm_and_submission(connection, firm, submission_id)
        require_exports_of(connection, firm_id, submission_id, answers, dataset)
        found = mentions(connection, firm, submission_id)
        at: dict[int, Place] = {
            record_id: (file, sheet or "", number)
            for record_id, file, sheet, number in connection.execute(
                select(r.id, r.file, r.sheet, r.row_number).where(r.firm_id == firm_id)
            )
        }
        joined = connection.execute(
            select(
                c.kind,
                c.left_record_id,
                c.left_slot,
                c.right_record_id,
                c.right_slot,
                c.confidence,
            ).where(
                c.firm_id == firm_id,
                c.submission_id == submission_id,
                c.verdict == "match",
                c.same_group,
            )
        ).all()

    # The stored groups: what its matches connect.
    parent: dict[tuple[str, Key], tuple[str, Key]] = {}

    def root(node: tuple[str, Key]) -> tuple[str, Key]:
        while parent.setdefault(node, node) != node:
            parent[node] = parent[parent[node]]
            node = parent[node]
        return node

    for kind, left, left_slot, right, right_slot, _ in joined:
        parent[root((kind, (left, left_slot)))] = root((kind, (right, right_slot)))

    truth = _truth_of(dataset, answers, found, at)
    difficulty = _difficulties(dataset)
    kinds = {}
    for kind in t.MATCH_KINDS:
        # Each mention of this kind with the rows it speaks on.
        rows_of: dict[tuple[str, Key], list[Place]] = {
            (kind, key(m)): [at[record] for record in (m.record_id, *m.linked)]
            for m in found
            if m.kind == kind
        }

        # A name filled down, or a contact's own for a row linking an account, is written elsewhere.
        written: dict[Place, set[Place]] = defaultdict(set)
        for mention in found:
            if mention.kind == kind:
                names = (mention.facts.get(f) for f in ("first_name", "last_name", "name"))
                shown = {at[f.record_id] for f in names if f}
                for record in (mention.record_id, *mention.linked):
                    written[at[record]] |= shown

        def level(
            label: str,
            a: Place,
            b: Place,
            kind: str = kind,
            written: dict[Place, set[Place]] = written,
        ) -> str:
            rows = {a, b} | written.get(a, set()) | written.get(b, set())
            said = [difficulty.get((kind, label, row), "easy") for row in rows]
            return max(said, key=LEVELS.index)

        # Expected: the key's pairs of rows, where each row has a mention of that person.
        seen: dict[str, dict[Place, set[tuple[str, Key]]]] = defaultdict(lambda: defaultdict(set))
        said_by: dict[tuple[str, Key], Mention] = {
            (kind, key(m)): m for m in found if m.kind == kind
        }
        for node, rows in rows_of.items():
            if label := truth.get(node):
                for row in rows:
                    if (kind, label, row) in difficulty:
                        seen[label][row].add(root(node))
        levels = {name: Level() for name in LEVELS}
        for label, by_row in sorted(seen.items()):
            for a, b in combinations(sorted(by_row), 2):
                of = levels[level(label, a, b)]
                of.expected += 1
                if by_row[a] & by_row[b]:
                    of.found += 1
                    continue
                # Which mention of a row is meant is not stored, only its group.
                sides = [
                    said_by[node]
                    for node, rows in rows_of.items()
                    if truth.get(node) == label and {a, b} & set(rows)
                ]
                if kind == "person" and (why := _why_missed(sides)):
                    setattr(of, why, getattr(of, why) + 1)

        groups: dict[tuple[str, Key], list[tuple[str, Key]]] = defaultdict(list)
        for node in rows_of:
            groups[root(node)].append(node)
        wrong: dict[tuple[Place, Place], str] = {}
        unjudged = 0
        for members in groups.values():
            for left, right in combinations(members, 2):
                if left not in truth or right not in truth:
                    unjudged += 1
                elif truth[left] != truth[right]:
                    a, b = sorted((rows_of[left][0], rows_of[right][0]))
                    levels_said = (level(truth[left], a, a), level(truth[right], b, b))
                    wrong[a, b] = max(levels_said, key=LEVELS.index)
        for name, count in Counter(wrong.values()).items():
            levels[name].wrong = count
        made: dict[str, Made] = defaultdict(Made)
        for of_kind, left, left_slot, right, right_slot, confidence in joined:
            if of_kind != kind:
                continue
            counted = made[f"{confidence:.2f}"]
            counted.pairs += 1
            two = truth.get((kind, (left, left_slot))), truth.get((kind, (right, right_slot)))
            if None in two:
                counted.unjudged += 1
            elif two[0] != two[1]:
                counted.wrong += 1
        lines = tuple(
            f"{place(a[0], a[1] or None, a[2])} and {place(b[0], b[1] or None, b[2])}"
            for a, b in sorted(wrong)
        )
        surest = dict(sorted(made.items(), reverse=True))
        kinds[kind] = KindScores(levels, unjudged, lines, surest)
    return MatchScores(firm, submission_id, kinds)
