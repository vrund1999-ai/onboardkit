# E21-S1: Put uncertain pairs to the AI service

| Epic | Size | Depends on |
|---|---|---|
| [E21: Judgment for uncertain matches](../../../epics/m2-mapping-and-matching-epics.md#e21-judgment-for-uncertain-matches) | M | E18, E20 |

## User story

As an operations person, I want a second opinion with a reason on the pairs the rules could not decide.

## Scope

- `onboardkit judge --firm NAME` asks about the uncertain candidates that have no answer yet, up to `--limit` (default 20), since each is a billed request.
- The answer (same, different or unsure, a confidence, a short reason) is kept beside the candidate and shown by `onboardkit matches`.
- It changes no verdict, no group and nothing in the model.

**Out of scope**

- Applying anything (E22).
- Measuring how right the answers are (E24).
- Asking about pairs the rules did not keep as candidates.

## Technical design

- What is sent is a `MatchPayload` (E18-S1): words with digits masked; dates, numbers, accounts and the household only as same, different or missing.
- The request goes through `assist.record.suggest`. Asking stops at the first request that brings no answer.
- Table `match_suggestion`, firm scoped, referring to the candidate. Matching again replaces candidates and their answers. New migration.

## Files to create or change

- `src/onboardkit/matching/judge.py`, `matching/store.py`, `cli.py`, `model/tables.py`, a migration
- `tests/matching/test_judge.py`

## Acceptance criteria

- [ ] With a stand-in for the service, every uncertain candidate gets an answer with a reason, and no verdict or group changes.
- [ ] No digit of either record is in what is sent.
- [ ] With the service off or away, the command says so and finishes.
- [ ] A live run on the `typical` sample succeeds (run by hand; in the pull request's evidence).

## Test plan

Database tests with a fake client on the sample dataset.
