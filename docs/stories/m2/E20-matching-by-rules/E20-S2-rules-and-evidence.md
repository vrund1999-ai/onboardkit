# E20-S2: Match people and households by rules

| Epic | Size | Depends on |
|---|---|---|
| [E20: Matching by rules](../../../epics/m2-mapping-and-matching-epics.md#e20-matching-by-rules) | L | E20-S1 |

## User story

As an operations person, I want plain matches made for me with their reasons, so that I only look at the hard ones.

## Context

Mess makes names vary (nicknames, initials, typos, surname changes) and splits or duplicates CRM households (see the [mess catalogue](../../../mess-catalogue.md)).

## Scope

- Candidate pairs across and within sources, for people and for households.
- Evidence for and against each: name, date of birth, email, phone, address, tax id digits, shared account, shared household.
- A confidence and a verdict: `match`, `uncertain` or `different`.
- Grouping of pairs into candidate groups.

**Out of scope**

- Nickname dictionaries and other judgment (E21).
- Applying a match (E22).

## Technical design

- Only pairs that share something (account, surname, email, phone, address) are compared.
- Each rule is named and has a fixed confidence, in one table in `matching/rules.yaml`. The number is a ranking until E24 measures it.
- Strong evidence against (two different dates of birth, different suffixes such as Jr. and Sr.) keeps a pair out of `match` whatever else agrees.
- A group is never formed through a pair that carries strong evidence against another member.
- The same input gives the same pairs, order and confidences.
- Two names written side by side on one row are two people, which is strong evidence against.
- People are matched, then households, then people again, so that a shared household counts as evidence.

## Files to create or change

- `src/onboardkit/matching/rules.py`, `rules.yaml`, `groups.py`
- `tests/matching/test_rules.py`, `test_groups.py`

## Acceptance criteria

- [ ] On the `clean` sample, the groups are exactly the people and households of the truth. This is counted on mentions, not on the key's row pairs: a book row names the household's adults, who are not always the owners the key lists for that row.
- [ ] Two family members who share address and surname are not matched.
- [ ] Every verdict lists the evidence behind it.
- [ ] No step calls the AI service.

## Test plan

Table-driven tests per rule; group tests with contradicting members; the clean sample against the key.

## Risks and notes

- A wrong merge costs more than a missed one. When in doubt a rule returns `uncertain`.
