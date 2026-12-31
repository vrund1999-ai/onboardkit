# E26-S1: One queue, the most important first

| Epic | Size | Depends on |
|---|---|---|
| [E26: The review queue and its evidence](../../../epics/m3-review-and-audit-epics.md#e26-the-review-queue-and-its-evidence) | M | E22 |

## User story

As a reviewer, I want one list of what waits for me, so that my time goes to what matters most.

## Scope

- `onboardkit review list` shows the files of the latest submission that still need a mapping, then the person pairs of the latest matched submission that nobody has decided on.
- Files come first, the one with the most rows first: none of its rows reach the model until then.
- Pairs are ordered by the money in the accounts either record names (the largest balance any source states for each account), then by the rules' confidence.
- Household pairs are left out: deciding one changes nothing in the model.

## Files to create or change

- `src/onboardkit/review/queue.py`, `cli.py`

## Acceptance criteria

- [ ] Every undecided person pair is in the queue, and a decided one is not.
- [ ] Pairs are ordered by what is at stake.
- [ ] Files that need a mapping are listed first, the largest first.
- [ ] Each entry shows the number to decide it by and where both records are.

## Test plan

Database tests on the sample datasets, familiar and unfamiliar.
