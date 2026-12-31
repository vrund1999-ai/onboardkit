# M3 Stories

Implementation-ready stories for the epics in [M3: Human review and audit trail](../../epics/m3-review-and-audit-epics.md). Each story is its own file and carries the technical detail needed to build it.

Stories are written per epic when work on it is about to start. Written so far: E25.

## Story index

| Story | Title | Size | Depends on |
|---|---|---|---|
| **E25: The record of decisions** | | | |
| [E25-S1](E25-decision-record/E25-S1-record-what-people-decide.md) | Record who decided what, when and why | M | E22 |
| [E25-S2](E25-decision-record/E25-S2-record-what-thresholds-do.md) | Record what thresholds apply and take back | S | E25-S1 |

## Technical conventions

The [M2 conventions](../m2/README.md#technical-conventions) still apply. M3 adds:

- **The record is only added to.** Every decision goes through `model/log.py` in the same transaction as the change.
