# E26-S2: See the rows behind a pair side by side

| Epic | Size | Depends on |
|---|---|---|
| [E26: The review queue and its evidence](../../../epics/m3-review-and-audit-epics.md#e26-the-review-queue-and-its-evidence) | M | E26-S1 |

## User story

As a reviewer, I want everything needed to decide a pair in one place.

## Scope

- `onboardkit review show NUMBER` shows both records with the columns of their source rows as submitted, including the other rows that speak of the same contact.
- It shows what speaks for and against, the rule and its confidence, the AI service's answer if there is one, and earlier decisions about these two.

## Files to create or change

- `src/onboardkit/review/evidence.py`, `cli.py`

## Acceptance criteria

- [ ] Both sides show their rows' own columns and values, with file and row.
- [ ] The evidence, the suggestion and earlier decisions are shown.
- [ ] A number of another firm, or no number of the firm's, is refused.

## Test plan

Database tests on the sample dataset.
