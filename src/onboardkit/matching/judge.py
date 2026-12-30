"""Ask the AI service about the pairs the rules leave uncertain (E21).

An answer is kept beside the candidate for a person to read. It changes no verdict, no group and
nothing in the model.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict
from sqlalchemy import Engine, insert, select

from onboardkit.assist.payload import MatchPayload, Outcome, OutcomeName, TextName, match_payload
from onboardkit.assist.record import suggest
from onboardkit.ingest.submit import firm_and_submission, latest_matched
from onboardkit.matching.mentions import Mention, mentions
from onboardkit.matching.rules import Key, key
from onboardkit.model import tables as t

DEFAULT_LIMIT = 20
TEXTS: tuple[TextName, ...] = (
    "first_name",
    "last_name",
    "suffix",
    "email",
    "street",
    "city",
    "state",
)

# Fixed wording: nothing from any file.
INSTRUCTIONS = """\
You are helping a financial advisory firm decide whether two records from its systems are about \
the same person, or the same household.
The message is JSON. "texts" holds facts in words, as each of the two records states them; a null \
means the record does not state it. "outcomes" holds facts that were compared before you saw them: \
whether they are the same, different, or missing on a side. Every digit has been replaced by 9, so \
never draw a conclusion from digits. Rules could not decide this pair.
Answer same, different or unsure. Prefer unsure to a guess: merging two people's records is far \
worse than leaving them apart. State your confidence from 0 to 1 and one short reason.
"""


class Judgment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    answer: Literal["same", "different", "unsure"]
    confidence: float
    reason: str


@dataclass(frozen=True)
class Judged:
    uncertain: int  # pairs without a suggestion before this run
    suggested: int
    why_not: str = ""  # why asking stopped early


def _value(mention: Mention, fact: str) -> str | None:
    found = mention.facts.get(fact)
    return None if found is None or found.shared else found.value


def _compared(left: set[str], right: set[str]) -> Outcome:
    if not left or not right:
        return Outcome.MISSING
    return Outcome.SAME if left & right else Outcome.DIFFERENT


def _one(mention: Mention, fact: str) -> set[str]:
    value = _value(mention, fact)
    return {value.casefold()} if value else set()


def payload_of(left: Mention, right: Mention, shared_household: bool) -> MatchPayload:
    """What is sent about a pair: its words with digits masked, everything else as outcomes."""
    texts: dict[TextName, tuple[str | None, str | None]] = {}
    for name in TEXTS:
        pair = (left.facts.get(name), right.facts.get(name))
        if any(pair):
            texts[name] = (
                pair[0].value if pair[0] else None,
                pair[1].value if pair[1] else None,
            )
    if left.kind == "household":
        texts["household_name"] = (_value(left, "name"), _value(right, "name"))
    facts: dict[OutcomeName, str] = {
        "date_of_birth": "date_of_birth",
        "phone": "phone",
        "tax_id": "tax_id_last4",
        "postal_code": "postal_code",
    }
    outcomes = {
        name: _compared(_one(left, fact), _one(right, fact)) for name, fact in facts.items()
    }
    outcomes["account"] = _compared(
        {a.value for a in left.accounts}, {a.value for a in right.accounts}
    )
    outcomes["household"] = Outcome.SAME if shared_household else Outcome.MISSING
    return match_payload(left.kind, texts, outcomes)


def judge(
    engine: Engine,
    firm: str,
    submission_id: int | None = None,
    limit: int = DEFAULT_LIMIT,
    client: Any = None,
) -> Judged:
    """Ask about up to ``limit`` uncertain pairs that have no suggestion yet, surest first.

    Stops at the first request that brings no answer: the next would most likely fail the same way.
    """
    c, e, s = t.match_candidate.c, t.match_evidence.c, t.match_suggestion.c
    with engine.connect() as connection:
        if submission_id is None:
            submission_id = latest_matched(connection, firm)
        firm_id = firm_and_submission(connection, firm, submission_id)
        asked = select(s.candidate_id).where(s.firm_id == firm_id)
        waiting = connection.execute(
            select(t.match_candidate)
            .where(
                c.firm_id == firm_id,
                c.submission_id == submission_id,
                c.verdict == "uncertain",
                c.id.not_in(asked),
            )
            .order_by(c.confidence.desc(), c.id)
        ).all()
        sides: dict[Key, Mention] = {key(m): m for m in mentions(connection, firm, submission_id)}
        housemates = set(
            connection.execute(
                select(e.candidate_id).where(
                    e.firm_id == firm_id, e.fact == "household", e.supports
                )
            ).scalars()
        )

    suggested = 0
    for row in waiting[:limit]:
        payload = payload_of(
            sides[row.left_record_id, row.left_slot],
            sides[row.right_record_id, row.right_slot],
            row.id in housemates,
        )
        said = suggest(engine, firm, payload, Judgment, INSTRUCTIONS, client=client)
        if said.answer is None:
            return Judged(len(waiting), suggested, said.why_not)
        with engine.begin() as connection:
            connection.execute(
                insert(t.match_suggestion).values(
                    firm_id=firm_id,
                    candidate_id=row.id,
                    answer=said.answer.answer,
                    confidence=round(min(max(said.answer.confidence, 0.0), 1.0), 2),
                    reason=" ".join(said.answer.reason.split())[:200],
                )
            )
        suggested += 1
    return Judged(len(waiting), suggested)
