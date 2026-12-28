# E13-S3: Ask what became of a row

| Epic | Size | Depends on |
|---|---|---|
| [E13: Lineage](../../../epics/m1-ingestion-epics.md#e13-lineage) | M | E13-S1 |

## User story

As an onboarding analyst, I want to point at a source row and see what happened to it, so that nothing disappears unexplained.

## Context

Row roles and reasons (E11) and clean values and flags (E12-S4) are stored. Why a data row created nothing is only printed when the model is built, and then lost.

## Scope

- Store why a row was not fully used.
- `onboardkit trace row FILE ROW [--sheet NAME] --firm NAME [--submission N]`.

**Out of scope:** the full intake report (E15), which will use what is stored here.

## Technical design

`source_record.unused_reason` (migration), written and cleared by the build. The command prints the original cells, the row's role and reason, its clean values and flags, and the facts it became. A data row that became nothing says why: no usable key, a repeat, an unknown contact, or another row already supplied each fact. The submission defaults to the latest one holding the file.

## Files to create or change

`model/tables.py`, a migration, `standardize/build.py`, `lineage/`, `cli.py`, tests.

## Acceptance criteria

- [ ] Every data row of the demo dataset shows at least one fact it became, or a reason it did not.
- [ ] A row that is not data shows its role and reason.
- [ ] Rows of the advisor sheets are addressed by sheet and row.
- [ ] A row that does not exist says so and exits `1`.

## Test plan

A database test walking every row of all presets.

## Risks and notes

A row of an earlier submission shows its values, but no facts once the model has been rebuilt from a later one. The output says so.
