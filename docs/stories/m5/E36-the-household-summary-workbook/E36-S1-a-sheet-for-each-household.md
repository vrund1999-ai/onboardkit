# E36-S1: A sheet for each household

| Epic | Size | Depends on |
|---|---|---|
| [E36: The household summary workbook](../../../epics/m5-client-ready-reporting-epics.md#e36-the-household-summary-workbook) | M | E13, E34 |

## User story

As an advisor, I want each household on its own sheet, so that I can see who is in it and what they hold.

## Scope

- `onboardkit workbook write --firm ... --out file.xlsx`.
- A household's sheet lists its members, and its accounts with number, type, owners, status, balance, the source of that balance and its date.
- The balance is the one from the source first in the firm's order of belief (E34) that states one.
- Closed accounts are listed apart and left out of totals.
- An account whose owners are in two households is listed once, under the first by name, so that it counts once.
- Accounts that belong to no household are listed on their own sheet, so that nothing is silently left out.

## Acceptance criteria

- [ ] Every household of the model has a sheet with its members and accounts.
- [ ] Changing the order of belief changes which balance is shown.

## Test plan

Database tests on the sample dataset; the written workbook is read back and checked.
