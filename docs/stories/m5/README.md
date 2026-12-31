# M5 Stories

Implementation-ready stories for the epics in [M5: Client-ready reporting](../../epics/m5-client-ready-reporting-epics.md). Each story is its own file and carries the technical detail needed to build it.

Stories are written per epic when work on it is about to start. Written so far: E36.

## Story index

| Story | Title | Size | Depends on |
|---|---|---|---|
| **E36: The household summary workbook** | | | |
| [E36-S1](E36-the-household-summary-workbook/E36-S1-a-sheet-for-each-household.md) | A sheet for each household | M | E13, E34 |
| [E36-S2](E36-the-household-summary-workbook/E36-S2-an-overview-with-totals.md) | An overview with totals | S | E36-S1 |
| [E36-S3](E36-the-household-summary-workbook/E36-S3-the-same-inputs-the-same-file.md) | The same inputs give the same file | S | E36-S2 |

## Technical conventions

The [M2 conventions](../m2/README.md#technical-conventions) still apply. The workbook is written with `openpyxl`. Cells with text from a firm's files are written as text, never as formulas.
