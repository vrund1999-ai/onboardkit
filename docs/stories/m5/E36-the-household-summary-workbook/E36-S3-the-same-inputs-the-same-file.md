# E36-S3: The same inputs give the same file

| Epic | Size | Depends on |
|---|---|---|
| [E36: The household summary workbook](../../../epics/m5-client-ready-reporting-epics.md#e36-the-household-summary-workbook) | S | E36-S2 |

## User story

As a lead, I want a report I can produce again, so that two copies can be compared.

## Scope

- Nothing that depends on when the file was written goes into it, including the file's own properties.
- Rows and sheets have a fixed order.

## Acceptance criteria

- [ ] Writing twice from the same data gives byte-identical files.
- [ ] A changed balance changes the file.

## Test plan

Database tests on the sample dataset; the written workbook is read back and checked.
