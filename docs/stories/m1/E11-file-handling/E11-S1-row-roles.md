# E11-S1: Row roles

| | |
|---|---|
| **Epic** | [E11: Real-world file handling](../../../epics/m1-ingestion-epics.md#e11-real-world-file-handling) |
| **Size** | M |
| **Depends on** | E10-S3 |
| **Blocks** | E11-S2, E12, E15 |

## User story

As an onboarding specialist, I want every stored row marked as what it is, with a reason, so that titles, spacers, trailers and side sheets are not mistaken for clients, and nothing is dropped without saying so.

## Context

E10 stores every row as written. This story decides which rows are data. The rows themselves are never changed or removed.

## Scope

**In scope**
- A role and reason on every stored row of a recognized file.
- Finding the header wherever it sits in the first rows, on every sheet.
- Ignoring summary and archive sheets, blank rows and trailer lines, and counting them in the command output.

**Out of scope**
- Filling in household names (E11-S2), encodings (E11-S3), changing values (E12), unknown layouts.

## Technical design

- Roles: `preamble`, `header`, `data`, `blank`, `trailer`, `ignored`.
- `source_record` gains `role` and `role_reason` (migration `0004`), both empty when the file has a stated source but no recognized layout.
- `layouts.yaml` gains, per layout, `trailer` (the text a trailer line starts with) and `ignored_sheets` (name to reason).
- `onboardkit.ingest.classify` is a pure function of the layout and the rows. A sheet's header is the first of its first 10 rows holding the layout's header cells; a later row identical to it is also a `header`. A sheet with no header is `ignored`.
- A trailer is a row whose only filled cell starts with the trailer text.
- `ingest` and `submissions show` print the number of rows per role for each file.

## Files to create or change

- `src/onboardkit/ingest/classify.py`, `layouts.yaml`, `recognize.py`, `load.py`, `submit.py`
- `src/onboardkit/model/tables.py`, migration `0004_row_roles.py`, `src/onboardkit/cli.py`

## Acceptance criteria

- [ ] For each preset, the rows marked `data` are exactly the rows the answer key says hold records, apart from those on the archive sheet.
- [ ] Every row of a recognized file has a role, and every role other than `data` has a reason.
- [ ] Archive and summary sheets are `ignored` with a reason; every advisor sheet is read.
- [ ] A header moved down by extra title rows is still found.
- [ ] The command output counts the rows of each role.

## Test plan

- Comparison with `truth/provenance.csv` (tests may read the answer key; the pipeline may not).
- Small hand-made files for moved headers, repeated headers, and a sheet without a header.

## Risks and notes

- Ignoring the archive sheet follows the epic. Its rows stay stored, so a later decision to use them needs no reload.
