# M3 Stories

Implementation-ready stories for the epics in [M3: Human review and audit trail](../../epics/m3-review-and-audit-epics.md). Each story is its own file and carries the technical detail needed to build it.

Stories are written per epic when work on it is about to start. Written so far: E25 to E31.

## Story index

| Story | Title | Size | Depends on |
|---|---|---|---|
| **E25: The record of decisions** | | | |
| [E25-S1](E25-decision-record/E25-S1-record-what-people-decide.md) | Record who decided what, when and why | M | E22 |
| [E25-S2](E25-decision-record/E25-S2-record-what-thresholds-do.md) | Record what thresholds apply and take back | S | E25-S1 |
| **E26: The review queue and its evidence** | | | |
| [E26-S1](E26-review-queue/E26-S1-one-queue-most-important-first.md) | One queue, the most important first | M | E22 |
| [E26-S2](E26-review-queue/E26-S2-the-rows-side-by-side.md) | See the rows behind a pair side by side | M | E26-S1 |
| **E27: Correcting, bulk decisions and undo** | | | |
| [E27-S1](E27-correcting-and-undo/E27-S1-undo-a-match-decision.md) | Undo a match decision | S | E25 |
| [E27-S2](E27-correcting-and-undo/E27-S2-withdraw-an-approved-mapping.md) | Withdraw an approved mapping | M | E19-S1, E25 |
| [E27-S3](E27-correcting-and-undo/E27-S3-decide-one-pattern-at-once.md) | Decide one pattern at once | M | E26-S1 |
| [E27-S4](E27-correcting-and-undo/E27-S4-split-a-record-from-its-group.md) | Split a record from its group | M | E27-S1 |
| **E28: Conflicting decisions** | | | |
| [E28-S1](E28-conflicting-decisions/E28-S1-flag-disagreements.md) | Flag disagreements for a lead | S | E25 |
| **E29: The backend API** | | | |
| [E29-S1](E29-backend-api/E29-S1-read-through-the-api.md) | Read the queue, evidence and record through the API | M | E26, E28 |
| [E29-S2](E29-backend-api/E29-S2-decide-on-matches.md) | Decide on matches through the API | M | E29-S1, E27 |
| [E29-S3](E29-backend-api/E29-S3-decide-on-mappings.md) | Decide on mappings through the API | M | E29-S2 |
| **E30: The review screen** | | | |
| [E30-S1](E30-review-screen/E30-S1-work-the-queue.md) | Work the queue on screens | M | E29 |
| [E30-S2](E30-review-screen/E30-S2-map-files-on-screen.md) | Map an unfamiliar file on screen | S | E30-S1 |
| **E31: Progress and tracing** | | | |
| [E31-S1](E31-progress-and-tracing/E31-S1-review-progress.md) | See how far a firm's review is | S | E26, E28 |
| [E31-S2](E31-progress-and-tracing/E31-S2-decisions-behind-a-value.md) | From a value to the decisions that shaped it | S | E13-S2, E25, E29-S1 |

## Technical conventions

The [M2 conventions](../m2/README.md#technical-conventions) still apply. M3 adds:

- **The record is only added to.** Every decision goes through `model/log.py` in the same transaction as the change.
