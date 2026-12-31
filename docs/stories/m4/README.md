# M4 Stories

Implementation-ready stories for the epics in [M4: Reconciliation and exceptions](../../epics/m4-reconciliation-and-exceptions-epics.md). Each story is its own file and carries the technical detail needed to build it.

Stories are written per epic when work on it is about to start. Written so far: E32, E33 and E34.

## Story index

| Story | Title | Size | Depends on |
|---|---|---|---|
| **E32: Finding disagreements** | | | |
| [E32-S1](E32-finding-disagreements/E32-S1-accounts-a-source-lacks.md) | List the accounts a source lacks | M | E13 |
| [E32-S2](E32-finding-disagreements/E32-S2-values-that-differ.md) | List the figures that differ, apart from rounding | M | E32-S1 |
| [E32-S3](E32-finding-disagreements/E32-S3-score-against-the-answer-key.md) | Measure what is found against the known discrepancies | S | E32-S1, E32-S2 |
| **E33: Working the exceptions** | | | |
| [E33-S1](E33-working-the-exceptions/E33-S1-most-severe-first.md) | See the most severe exceptions first | S | E32 |
| [E33-S2](E33-working-the-exceptions/E33-S2-resolve-and-keep-the-record.md) | Resolve exceptions and keep the record | M | E33-S1, E25 |
| **E34: Source rules and health** | | | |
| [E34-S1](E34-source-rules-and-health/E34-S1-whom-a-firm-believes.md) | Say whom the firm believes | S | E32 |
| [E34-S2](E34-source-rules-and-health/E34-S2-health-and-trend.md) | See how well the sources agree | M | E34-S1 |

## Technical conventions

The [M2 conventions](../m2/README.md#technical-conventions) still apply.
