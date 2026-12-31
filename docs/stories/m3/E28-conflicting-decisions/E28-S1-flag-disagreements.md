# E28-S1: Flag disagreements for a lead

| Epic | Size | Depends on |
|---|---|---|
| [E28: Conflicting decisions](../../../epics/m3-review-and-audit-epics.md#e28-conflicting-decisions) | S | E25 |

## User story

As a lead, I want to see where two reviewers disagreed, so that neither view is lost without being looked at.

## Scope

- An item is a pair of records, or a file's mapping. It is flagged when a reviewer's decision on it differs from the one another reviewer left standing. Withdrawing another's decision counts.
- The latest decision applies; every earlier one stays on record.
- `review conflicts` lists the flagged items with both sides, and `review list` says when there are any.
- `review confirm NUMBER` records that a lead confirms the latest decision and clears the flag. A lead who disagrees decides again first.

## Acceptance criteria

- [ ] Two reviewers disagreeing on one item produces a flag showing who said what.
- [ ] One reviewer changing their own mind, or two agreeing, produces none.
- [ ] Confirming clears the flag and is itself on the record; a number that is not flagged is refused.

## Test plan

Unit tests on the rule; database tests on the sample dataset.
