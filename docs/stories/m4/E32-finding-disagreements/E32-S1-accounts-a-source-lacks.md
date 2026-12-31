# E32-S1: List the accounts a source lacks

| Epic | Size | Depends on |
|---|---|---|
| [E32: Finding disagreements](../../../epics/m4-reconciliation-and-exceptions-epics.md#e32-finding-disagreements) | M | E13 |

## User story

As a reviewer, I want to know which accounts one system has and another does not.

## Scope

- `onboardkit reconcile show --firm`, worked out from the model each time; nothing is stored.
- Only sources the firm delivered in the submission the model was built from can lack an account.
- A closed account is not reported missing from the book of business: the book keeps those on an archive sheet, which is not read. A closed account absent from that sheet too is therefore not found (E35).
- An account one of whose several owners has no CRM link is not reported (E35).

## Acceptance criteria

- [ ] Each account a delivered source lacks is named with that source, and says where the believed source has it.
- [ ] A source the firm did not deliver is never reported as lacking anything.
- [ ] A firm with no model is told to standardize first.

## Test plan

Unit tests of the comparison; a database test on the sample dataset.
