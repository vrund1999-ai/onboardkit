# E27-S2: Withdraw an approved mapping

| Epic | Size | Depends on |
|---|---|---|
| [E27: Correcting, bulk decisions and undo](../../../epics/m3-review-and-audit-epics.md#e27-correcting-bulk-decisions-and-undo) | M | E19-S1, E25 |

## User story

As a reviewer, I want to take back a mapping I should not have approved.

## Scope

- `mapping withdraw SUBMISSION --file PATH` puts the file back as it was before the approval: not mapped, its rows not used.
- If the submission is the one in the model, the model is built again without the file.
- A withdrawn mapping is no longer offered from memory.

## Acceptance criteria

- [ ] The file's rows and the model are as before the approval.
- [ ] The file is in the review queue again, and the record shows the withdrawal.
- [ ] Withdrawing where nothing is approved is refused.

## Test plan

Database tests on an unfamiliar sample dataset.
