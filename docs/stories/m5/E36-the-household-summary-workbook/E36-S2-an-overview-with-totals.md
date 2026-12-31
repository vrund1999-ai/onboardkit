# E36-S2: An overview with totals

| Epic | Size | Depends on |
|---|---|---|
| [E36: The household summary workbook](../../../epics/m5-client-ready-reporting-epics.md#e36-the-household-summary-workbook) | S | E36-S1 |

## User story

As an advisor, I want one page listing the households and their totals.

## Scope

- A first sheet with each household, its number of accounts and its total, and the firm's total.
- Accounts without a balance are counted and named, never taken as zero.

## Acceptance criteria

- [ ] Each household total equals the sum of the open balances on its sheet.
- [ ] The firm total equals the sum of the household totals and the unassigned accounts.

## Test plan

Database tests on the sample dataset; the written workbook is read back and checked.
