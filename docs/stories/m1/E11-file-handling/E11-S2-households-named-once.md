# E11-S2: Households named once

| | |
|---|---|
| **Epic** | [E11: Real-world file handling](../../../epics/m1-ingestion-epics.md#e11-real-world-file-handling) |
| **Size** | M |
| **Depends on** | E11-S1 |
| **Blocks** | E12 |

## User story

As a contributor, I want the household name carried down to every row of its block in the book of business, so that each account row says which household it belongs to.

## Context

The book writes the household on the first row of a block only; a blank spacer row ends the block. The stored cells must stay as written, so what is filled in is recorded beside them.

## Scope

**In scope**
- Carrying the household name down within a block.
- One function that returns a file's data rows as header-to-value, with the filled values applied and marked.

**Out of scope**
- Standardizing values (E12) and matching households across sources (M2).

## Technical design

- `source_record` gains `filled` (migration `0005`): a JSON object of column header to `{"value": ..., "from_row": n}`.
- `layouts.yaml` names the columns to fill down (`Household`) for the book of business.
- A block ends at a blank row or a header. A data row with an empty household and no block above it is left empty, and its reason says so.
- `onboardkit.ingest.records.data_rows(connection, firm_id, submission_file_id)` returns the values by header name, the row number, and which values were filled.

## Files to create or change

- `src/onboardkit/ingest/classify.py`, `records.py`, `load.py`, `layouts.yaml`
- `src/onboardkit/model/tables.py`, migration `0005_filled_values.py`

## Acceptance criteria

- [ ] Every data row of the demo book of business gets the name written at the top of its own block. A block whose name is missing from the workbook itself (the `households` mess does this on purpose) stays empty, with a reason, and these are exactly the blocks the answer key lists. (Corrected during implementation: the first wording expected a name on every row.)
- [ ] The stored cells are unchanged, and each filled value says which row it came from.
- [ ] A name is never carried across a blank row.
- [ ] CSV sources are unaffected.

## Test plan

- Block tests on hand-made rows; a comparison over the generated presets.

## Risks and notes

- A missing spacer row would merge two households. The generator always writes one; a warning belongs to the intake report (E15).
