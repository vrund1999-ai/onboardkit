# M4 Stories

Implementation-ready stories for the epics in [M4: Reconciliation and exceptions](../../epics/m4-reconciliation-and-exceptions-epics.md). Each story is its own file and carries the technical detail needed to build it.

Stories are written per epic when work on it is about to start. Written so far: E32.

## Story index

| Story | Title | Size | Depends on |
|---|---|---|---|
| **E32: Finding disagreements** | | | |
| [E32-S1](E32-finding-disagreements/E32-S1-accounts-a-source-lacks.md) | List the accounts a source lacks | M | E13 |
| [E32-S2](E32-finding-disagreements/E32-S2-values-that-differ.md) | List the figures that differ, apart from rounding | M | E32-S1 |
| [E32-S3](E32-finding-disagreements/E32-S3-score-against-the-answer-key.md) | Measure what is found against the known discrepancies | S | E32-S1, E32-S2 |

## Technical conventions

The [M2 conventions](../m2/README.md#technical-conventions) still apply.
