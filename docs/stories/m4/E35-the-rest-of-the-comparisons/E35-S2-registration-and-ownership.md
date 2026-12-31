# E35-S2: Compare registration and owners

| Epic | Size | Depends on |
|---|---|---|
| [E35: The rest of the comparisons](../../../epics/m4-reconciliation-and-exceptions-epics.md#e35-the-rest-of-the-comparisons) | M | E32 |

## User story

As a reviewer, I want to see where the sources disagree about who owns an account.

## Scope

- A book note `Sole owner: ...` on an account the custodian registers to two owners is a registration difference.
- A CRM that links some but not all of the custodian's owners is an ownership difference. One that links none is the account missing from the CRM.
- Names are not compared: a note naming someone other than a single custodian owner is not detected.

## Acceptance criteria

- [ ] Both are listed with what each source says.
- [ ] Every registration and ownership discrepancy of the answer key is found.

## Test plan

Unit tests of the comparison; `score-exceptions` against synthetic answer keys.
