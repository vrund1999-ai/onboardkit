# E35-S1: Compare account status

| Epic | Size | Depends on |
|---|---|---|
| [E35: The rest of the comparisons](../../../epics/m4-reconciliation-and-exceptions-epics.md#e35-the-rest-of-the-comparisons) | S | E32 |

## User story

As a reviewer, I want to see where one source holds an account closed and another open.

## Scope

- The custodian states a status. The book has no status column: a note starting `Closed` or `Active` states it, and otherwise the data sheets mean open and the archive sheet closed.
- Only closed against not closed is a disagreement: a restricted account listed as open is not one.

## Acceptance criteria

- [ ] A status difference is listed with both values and the cell.
- [ ] Every status discrepancy of the answer key is found.

## Test plan

Unit tests of the comparison; `score-exceptions` against synthetic answer keys.
