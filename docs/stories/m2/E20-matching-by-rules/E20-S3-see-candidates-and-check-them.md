# E20-S3: See the candidates and check them against the key

| Epic | Size | Depends on |
|---|---|---|
| [E20: Matching by rules](../../../epics/m2-mapping-and-matching-epics.md#e20-matching-by-rules) | M | E20-S2 |

## User story

As an operations person, I want to list what was matched and why; as the builder I want to know how much of it is wrong.

## Context

E22 will approve and apply candidates, so they need to be stored. Rebuilding the model replaces its entities, so candidates must not point at model ids.

## Scope

- `onboardkit match <submission> --firm NAME` computes and stores candidates.
- `onboardkit matches --firm NAME` lists them by verdict, with evidence and file, sheet and row.
- An evaluation that counts, by difficulty, expected pairs found, missed, and wrongly matched.

**Out of scope**

- Recorded scores that fail the build (E24).
- Approving (E22).

## Technical design

- Tables `match_candidate` and `match_evidence`, firm scoped, referring to source records. New migration.
- Running again replaces the candidates of that submission.
- Stored are matches, uncertain pairs and pairs kept apart by strong evidence. A pair with nothing in its favor is not a candidate.
- A row whose name is written on another row (filled down, or the contact's own for an account link) is counted at least as hard as that row.
- `evaluate/matches.py` compares pairs of rows with `entity_matches.csv`; it is the only part that reads `truth/`. Command: `onboardkit score-matches DATASET_DIR --firm NAME`.

## Files to create or change

- `src/onboardkit/matching/store.py`, `src/onboardkit/evaluate/matches.py`
- `src/onboardkit/cli.py`, `model/tables.py`, a migration
- `tests/matching/`, `tests/evaluate/test_matches.py`

## Acceptance criteria

- [ ] Every listed candidate shows its evidence and where each row is.
- [ ] On the `typical` sample, every `easy` expected pair is found, except where a row has no name to match on (an account link to a contact that is not in the contacts file).
- [ ] Wrong matches are counted apart from missed ones, and a test proves none on the `typical` sample.
- [ ] Two firms' candidates never mix, and the model's entities are unchanged by `match`.

## Test plan

Database tests of storing and replacing; evaluation tests with a hand-made key.

## Risks and notes

- The key labels difficulty from the generator's view. An `easy` pair the rules cannot find should be examined, and the rule or the label explained, not tuned around.
