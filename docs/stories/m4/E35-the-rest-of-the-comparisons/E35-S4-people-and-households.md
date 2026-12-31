# E35-S4: List the people and households a source lacks

| Epic | Size | Depends on |
|---|---|---|
| [E35: The rest of the comparisons](../../../epics/m4-reconciliation-and-exceptions-epics.md#e35-the-rest-of-the-comparisons) | M | E35-S3 |

## User story

As a lead, I want to see people and households one source holds and another lacks.

## Scope

- People the CRM has no contact for, and households the CRM or the book does not list.

## Acceptance criteria

- [ ] Every person and household entry of the answer key is found.
- [ ] `score-exceptions` leaves nothing not looked for.

## Test plan

Unit tests of the comparison; `score-exceptions` against synthetic answer keys.
