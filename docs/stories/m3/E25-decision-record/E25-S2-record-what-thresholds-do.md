# E25-S2: Record what thresholds apply and take back

| Epic | Size | Depends on |
|---|---|---|
| [E25: The record of decisions](../../../epics/m3-review-and-audit-epics.md#e25-the-record-of-decisions) | S | E25-S1 |

## User story

As a firm's owner of the data, I want the record to show what was merged without a person, and when it was undone.

## Scope

- When building the model applies a pair by a merge threshold that was not applied before, an entry says so, with `threshold` as who.
- When a pair a threshold had applied is no longer applied, an entry says so.
- A build that changes neither adds nothing.

## Files to create or change

- `src/onboardkit/standardize/apply.py`

## Acceptance criteria

- [ ] Each pair a threshold newly applies is recorded once, with its confidence.
- [ ] Each pair no longer applied by a threshold is recorded.
- [ ] Building again with nothing changed adds no entry.

## Test plan

Database tests on the sample dataset.
