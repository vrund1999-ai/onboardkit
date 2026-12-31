# E27-S1: Undo a match decision

| Epic | Size | Depends on |
|---|---|---|
| [E27: Correcting, bulk decisions and undo](../../../epics/m3-review-and-audit-epics.md#e27-correcting-bulk-decisions-and-undo) | S | E25 |

## User story

As a reviewer, I want to take back a decision I got wrong.

## Scope

- `merge undo NUMBER...` withdraws the decision on each candidate, and `merge undo-pair LEFT RIGHT` one made by hand. The pair waits again.
- The model changes at the next `merge apply`, as for any decision.
- The record keeps the decision and the withdrawal.

## Acceptance criteria

- [ ] After undoing and applying, the model is as if the decision had not been made.
- [ ] The pair is back in the queue, and the record shows both entries.
- [ ] Undoing where nothing was decided is refused, and nothing changes.

## Test plan

Database tests on the sample dataset.
