# E17-S2: Columns that mean nothing to the model

| Epic | Size | Depends on |
|---|---|---|
| [E17: Unfamiliar files in the test data](../../../epics/m2-mapping-and-matching-epics.md#e17-unfamiliar-files-in-the-test-data) | S | E17-S1 |

## User story

As someone building the mapping step, I want some columns that belong nowhere, so that "not carried over" is a suggestion that can be right or wrong.

## Context

Real exports carry internal codes and flags. A mapper that always finds a home for a column would look perfect on data without them.

## Scope

- With the setting on, each table gets one to three extra columns with plausible values (internal code, yes/no flag, rep initials, a sequence number).
- Some look close to a real concept (`Review Code`, `Ref Date`) without being one.
- The column key records them with the concept `none`.

**Out of scope**

- Extra columns that duplicate a real fact.

## Technical design

- `TableSpec` gets a list of filler columns, separate from `columns`, each with a header and a value maker. Fillers are not concepts and are not added to `concepts.yaml`.
- Values come from their own random stream, so fillers never change a real value.
- Trailer lines and record counts are unaffected.

## Files to create or change

- `src/onboardkit/datagen/unfamiliar.py`, `unfamiliar.yaml`, `sources/base.py`, `sources/writers.py`, `answer_keys/column_mappings.py`
- `tests/datagen/test_unfamiliar.py`

## Acceptance criteria

- [ ] Every filler column is in the key as `none`, at the position it has in the file.
- [ ] Removing the filler columns from an unfamiliar export leaves the same values as E17-S1 wrote.
- [ ] Output with the setting off is unchanged.

## Test plan

Unit tests; compare an unfamiliar dataset with and without fillers column by column.

## Risks and notes

- A filler that happens to look exactly like a real column would make the key arguable. Keep each one clearly about something else.
