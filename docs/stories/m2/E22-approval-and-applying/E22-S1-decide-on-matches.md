# E22-S1: Approve or reject a match

| Epic | Size | Depends on |
|---|---|---|
| [E22: Confidence, approval and applying](../../../epics/m2-mapping-and-matching-epics.md#e22-confidence-approval-and-applying) | M | E20 |

## User story

As an operations person, I want to see which matches are waiting for me and say which are right, so that nothing is merged on the strength of a suggestion alone.

## Scope

- `onboardkit merge waiting` lists the candidates of a submission that the rules call a match or leave uncertain and that have no decision.
- `onboardkit merge approve ID...` and `merge reject ID...` decide on candidates, by the number `matches` shows. Deciding again replaces the decision.
- `onboardkit merge same LEFT RIGHT` and `merge different LEFT RIGHT` decide on any two mentions of one kind, named `file:row:slot`, whether or not matching paired them.
- `onboardkit merge decisions` lists what was decided; `matches` shows it beside each pair.
- A decision is kept when the submission is matched again.

**Out of scope**

- Changing the model (E22-S2).
- Thresholds and anything applied without a person (E22-S3).
- Who decided, history and conflicting reviewers (M3).
- Carrying decisions to a later submission of the same files.

## Technical design

- Table `match_decision`, firm scoped, referring to the two mentions by source record and slot, not to the candidate, which matching replaces. One row per pair. New migration.
- A command naming several candidates decides on all or, if one is not the firm's, on none.

## Files to create or change

- `src/onboardkit/matching/decide.py`, `matching/store.py`, `cli.py`, `model/tables.py`, a migration
- `tests/matching/test_decide.py`, `tests/test_separate_firms.py`

## Acceptance criteria

- [ ] What is waiting can be listed, and a decided pair leaves the list.
- [ ] A candidate can be approved or rejected, and the decision survives matching again.
- [ ] Two mentions that matching did not pair can be declared the same or different.
- [ ] A decision changes no verdict, no group and nothing in the model.
- [ ] Another firm's candidate or mention cannot be decided on.

## Test plan

Database tests on the sample dataset.
