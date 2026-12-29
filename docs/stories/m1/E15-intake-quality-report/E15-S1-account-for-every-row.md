# E15-S1: Account for every row

| Epic | Size | Depends on |
|---|---|---|
| [E15: Intake quality report](../../../epics/m1-ingestion-epics.md#e15-intake-quality-report) | M | E11, E12, E13 |

## User story

As an onboarding analyst, I want to see how many rows of each file were used, so that I know nothing was lost on the way in.

## Context

Each file's outcome, each row's role and reason, and why a data row was not fully used are stored. `ingest` and `standardize` print parts of this as they run; nothing puts it together afterwards.

## Scope

- `onboardkit report SUBMISSION --firm NAME`, printed.
- Per file and per source: rows read, rows that are not data (by role and reason), data rows used fully, data rows not fully used (by reason), and data rows that added nothing new.
- A file that was not loaded, or has no recognized layout, with the reason.
- The rows behind any count, on request (`--rows`).

**Out of scope:** flagged values and data problems (E15-S2); saving to a file (E15-S3).

## Technical design

A new `report/` package reads what is stored and returns plain objects; the command line only prints them. Every read is limited to one firm. Which submission the model was built from is recorded (`submission.in_model`, with a migration), and `trace row` uses the same record. The model is the one built last, so the report needs the submission the model was built from: for a submission never standardized, or since replaced, it says so and exits `1`.

## Files to create or change

`report/`, `cli.py`, `model/tables.py`, a migration, `standardize/apply.py`, `lineage/`, tests, `docs/getting-started.md`, `docs/architecture.md`. The separation test (E14-S3) must run the new command.

## Acceptance criteria

- [ ] For every file of the demo dataset, the categories add up to the rows read.
- [ ] Every row that is not used fully appears with a reason.
- [ ] A file that was not loaded appears with its reason.
- [ ] A submission the model was not built from says so and exits `1`.

## Test plan

A database test over all presets that checks the sums against the stored rows.

## Risks and notes

Whether a data row added nothing is worked out from its origins, as `trace row` does. The two must use the same code so they never disagree.
