# E13-S1: Every origin names its cell

| Epic | Size | Depends on |
|---|---|---|
| [E13: Lineage](../../../epics/m1-ingestion-epics.md#e13-lineage) | M | E12 |

## User story

As an onboarding analyst, I want each clean value to point at one cell, so that I can check it without searching a row.

## Context

E12-S5 stores a `value_origin` row for every fact: the source record (file, sheet, row) and the original text. It does not store the column, so a row with two equal texts, or a long one, leaves the cell unclear. The table also has no index for looking origins up.

## Scope

- Record the column with every origin.
- Index the lookups that E13-S2 and E13-S3 need.
- A check over a whole dataset that every origin matches its cell.

**Out of scope:** a graphical view; history of earlier builds (rebuilding replaces the model and its origins).

## Technical design

`value_origin.column_name` (migration). It is empty for the one origin that has no column: a balance date taken from the report date line above the header; there the original text must be part of a cell of that row.

If a value was filled down from a row above (E11-S2), the origin names the row the text is written on. No filled column reaches the model today, so this is a rule with a test, not a change in behaviour.

## Files to create or change

`model/tables.py`, a migration, `standardize/build.py`, tests, `docs/data-model.md`.

## Acceptance criteria

- [ ] For every origin in the `clean`, `typical` and `nightmare` datasets, the cell at its file, sheet, row and column holds the original text.
- [ ] Every stored fact still has at least one origin.
- [ ] Looking up the origins of one entity uses an index.

## Test plan

A database test that reads the exported files themselves, not the stored rows, and compares every origin.

## Risks and notes

An account's facts may come from several files; each origin stands alone.
