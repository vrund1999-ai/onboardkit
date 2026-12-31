# E27-S4: Split a record from its group

| Epic | Size | Depends on |
|---|---|---|
| [E27: Correcting, bulk decisions and undo](../../../epics/m3-review-and-audit-epics.md#e27-correcting-bulk-decisions-and-undo) | M | E27-S1 |

## User story

As a reviewer, I want to say that one record does not belong with the others it was grouped with.

## Scope

- `review split MENTION` rejects that mention against every other mention it is joined to by approvals, threshold merges or the rules' grouped matches.
- The model changes at the next `merge apply`.

## Acceptance criteria

- [ ] After splitting and applying, the mention shares no client with the others, and they stay together.
- [ ] Each rejection is on the record.
- [ ] A mention that is joined to nothing is refused.

## Test plan

Database tests on the sample dataset.
