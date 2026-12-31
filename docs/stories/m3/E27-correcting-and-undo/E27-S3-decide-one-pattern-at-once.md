# E27-S3: Decide one pattern at once

| Epic | Size | Depends on |
|---|---|---|
| [E27: Correcting, bulk decisions and undo](../../../epics/m3-review-and-audit-epics.md#e27-correcting-bulk-decisions-and-undo) | M | E26-S1 |

## User story

As a reviewer, I want to decide together the pairs that are alike for the same reason.

## Scope

- `review patterns` groups the waiting person pairs by the rule that made them, with how many each holds.
- `review approve-all --rule NAME` and `reject-all` say what they would decide, and decide only with `--yes`.
- A pair the rules kept apart because another record conflicts is never decided in bulk.

## Acceptance criteria

- [ ] Without `--yes` nothing changes, and what would be decided is shown.
- [ ] With it, exactly the waiting pairs of that rule are decided, and each is on the record.
- [ ] A pair kept apart by a conflict is left waiting.

## Test plan

Database tests on the sample dataset.
