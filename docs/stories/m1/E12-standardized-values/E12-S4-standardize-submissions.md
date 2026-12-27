# E12-S4: Standardize a submission and record the changes

| Epic | Size | Depends on |
|---|---|---|
| [E12: Standardized values](../../../epics/m1-ingestion-epics.md#e12-standardized-values) | L | E12-S1, E12-S2, E12-S3 |

## User story

As an onboarding analyst, I want to standardize everything I submitted and see what changed and what needs my attention.

## Context

E10 and E11 store every row as written and mark its role. Nothing converts values yet.

## Scope

- A column map per layout saying which converter each column uses.
- Standardized values stored beside the original row, with every change and flag.
- A command: `onboardkit standardize <submission> --firm NAME`.

**Out of scope:** creating households, clients or accounts (E12-S5); the full intake report (E15).

## Technical design

A `standardized` JSON column on `source_record` (migration 0007): for each mapped column, `{"value", "changed", "flags"}`. The original stays in `raw_text`; a value filled down by E11-S2 is used and remains marked there. Running again recomputes and gives the same result.

The command prints, per file, the number of values read, changed and flagged, and counts by flag. `--show-flags` lists file, sheet, row, column, original and reason. Exit codes follow E10-S3.

## Files to create or change

`src/onboardkit/standardize/{columns.yaml,apply.py}`, a migration, `cli.py`, tests, `docs/getting-started.md`.

## Acceptance criteria

- [ ] Every data row of a recognized file has a result for every mapped column; other rows have none.
- [ ] Stored original text is unchanged.
- [ ] Every value that differs from its original is marked changed.
- [ ] Running twice gives identical results.
- [ ] A firm's submission cannot be standardized under another firm's name.

## Test plan

Database tests on all presets, including a repeat run.

## Risks and notes

Keeping results on the source record means custodian owner names, mailing address and tax id digits are standardized now although no client can receive them until matching (M2).
