# E15-S2: Say what needs attention

| Epic | Size | Depends on |
|---|---|---|
| [E15: Intake quality report](../../../epics/m1-ingestion-epics.md#e15-intake-quality-report) | M | E15-S1 |

## User story

As an onboarding analyst, I want the report to list what a person has to look at, so that problems are found before the data is used.

## Context

Values that could not be read, or were read with doubt, are flagged (E12). Missing required facts are kept as gaps that [the model](../../../data-model.md) says the report will show. A repeated account balance or holding is recorded as a reason.

A repeated contact id is not. A second CRM contacts row with the same id and different details builds no second client, is not flagged, and `trace row` says it "states nothing another row had not supplied". That is wrong, and this story fixes it.

## Scope

- Values standardized: how many changed, by file and column.
- Values that need attention: each flag, with file, row, column and original text, and what the flag means in plain words.
- Required facts missing from the model, by thing and fact.
- Repeated keys within a source: contact ids, linked accounts, balances and holdings. A repeat that disagrees with the first row is told apart from an exact copy.

**Out of scope:** differences between sources (M4); deciding which row is right.

## Technical design

The build records a repeated key as the row's reason, naming what differs, and links the row to the first one (`source_record.repeat_of_id`, with a migration), so `trace row` and the report agree. The first row still wins: a later row that disagrees gives the model nothing, and one that only fills in what the first left empty is used as before. Flagged values and missing facts are counted by default and listed with `--rows`; disagreements are always listed. The required facts are listed only in the data model page today; this story adds them to `model/entities.py`, with a test that the two agree.

## Files to create or change

`standardize/build.py`, `model/`, a migration, `lineage/`, `report/`, `cli.py`, tests, `docs/data-model.md`.

## Acceptance criteria

- [ ] Every flagged value of the submission is listed once, with its cell.
- [ ] Every missing required fact of the model is listed.
- [ ] A contact id repeated with different details is reported as a disagreement, by the report and by `trace row`.
- [ ] An exact repeat is reported as a copy, not as a problem.

## Test plan

Unit tests on small files for each kind of repeat and missing fact; a database test comparing flag counts with `standardize`.

## Risks and notes

Some flags are very common: `two_digit_year` alone is on hundreds of values of the demo dataset. The report counts by flag first and lists rows after, so the rare ones are not buried.
