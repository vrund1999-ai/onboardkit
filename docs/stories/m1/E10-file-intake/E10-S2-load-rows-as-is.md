# E10-S2: Load file content as-is

| | |
|---|---|
| **Epic** | [E10: File intake](../../../epics/m1-ingestion-epics.md#e10-file-intake) |
| **Size** | M |
| **Depends on** | E10-S1 |
| **Blocks** | E10-S3, E11, E13 |

## User story

As a contributor, I want every row of every submitted file stored exactly as written, so that cleaning can never lose anything and every later value can be traced back.

## Context

Nothing is interpreted here. Titles, headers, blank rows, trailers, and summary sheets are all rows and all stored; deciding what each one is belongs to E11. The stored rows are the lineage anchor (`source_record`).

## Scope

**In scope**
- CSV and Excel readers that return every row of every sheet.
- Writing those rows to `source_record`, per submission file.
- One unreadable file does not stop the others.

**Out of scope**
- Header detection, row classification, and encodings beyond UTF-8 (E11); any change to a value (E12).

## Technical design

- `source_record` gains `submission_file_id` (migration `0003`), part of a firm-scoped foreign key.
- `raw_text` holds the row's cells as a JSON array of strings, so the cells can be recovered exactly. Excel cells are written as the stored value: dates as ISO 8601, numbers without formatting, empty cells as `""`.
- `row_number` is the 1-based line where the CSV record starts, or the worksheet row.
- CSV files are read as UTF-8 with an optional byte order mark. Anything that cannot be decoded or parsed makes the file `unreadable`, with the reason in `detail`, and none of its rows are stored.
- Each file is loaded in its own savepoint.
- One `source_system` per firm and source kind, created on first use.

## Files to create or change

- `src/onboardkit/ingest/read.py`, `load.py`
- `src/onboardkit/model/tables.py`, `src/onboardkit/db/migrations/versions/0003_record_file.py`
- `tests/ingest/`, `tests/db/`

## Acceptance criteria

- [ ] For every file of the demo dataset, the stored row count equals the rows in the file, and the stored cells equal the file's cells.
- [ ] Every sheet of the workbook is stored.
- [ ] A corrupted or undecodable file is reported as unreadable, and the other files load.
- [ ] Leading zeros and text-formatted amounts are unchanged.

## Test plan

- `db` tests comparing stored rows with an independent read of the files.
- A truncated workbook and a non-UTF-8 CSV.

## Risks and notes

- Files are read whole into memory, which is fine at the project's sizes (M6 covers larger loads).
