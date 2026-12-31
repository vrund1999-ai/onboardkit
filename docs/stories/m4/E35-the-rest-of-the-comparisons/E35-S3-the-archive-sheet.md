# E35-S3: Read the book's archive sheet

| Epic | Size | Depends on |
|---|---|---|
| [E35: The rest of the comparisons](../../../epics/m4-reconciliation-and-exceptions-epics.md#e35-the-rest-of-the-comparisons) | M | E32 |

## User story

As a reviewer, I want closed accounts not reported as missing, and real gaps among them found.

## Scope

- The `Archive` sheet, which intake leaves out of the model, is read for account number, balance, type and status.
- An account on it is not missing from the book. A closed account on neither sheet is.
- An account only the book holds, and marks closed, is listed once as stale. One it shows as open is missing from the others.
- A book with no archive sheet keeps the old behaviour: closed accounts are not reported missing from it.
- A book writing only `IRA` cannot be told apart from a traditional IRA where the custodian says rollover; such cases are not found.

## Acceptance criteria

- [ ] No closed account on the archive sheet is reported missing from the book.
- [ ] Every stale entry of the answer key is found.

## Test plan

Unit tests of the comparison; `score-exceptions` against synthetic answer keys.
