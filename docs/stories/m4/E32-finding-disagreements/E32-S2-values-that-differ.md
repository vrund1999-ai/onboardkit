# E32-S2: List the figures that differ, apart from rounding

| Epic | Size | Depends on |
|---|---|---|
| [E32: Finding disagreements](../../../epics/m4-reconciliation-and-exceptions-epics.md#e32-finding-disagreements) | M | E32-S1 |

## User story

As a reviewer, I want to see where two systems say different things about an account, and ignore rounding.

## Scope

- Balance and account type. The custodian is believed, then the CRM, then the book.
- A balance within $1 or 0.1 percent of the believed one is marked as within tolerance; `--material` leaves those out.
- A plain `IRA` agrees with a traditional or rollover IRA, which only say more.
- Status, registration and ownership are E35.

## Acceptance criteria

- [ ] Each difference shows both values, whose is believed, and the row that disagrees.
- [ ] A difference within tolerance is marked, and can be left out.

## Test plan

Unit tests of the comparison, the order of belief and the tolerance.
