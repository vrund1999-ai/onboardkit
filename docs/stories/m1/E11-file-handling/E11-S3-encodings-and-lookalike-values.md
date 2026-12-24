# E11-S3: Encodings and look-alike values

| | |
|---|---|
| **Epic** | [E11: Real-world file handling](../../../epics/m1-ingestion-epics.md#e11-real-world-file-handling) |
| **Size** | M |
| **Depends on** | E11-S1 |
| **Blocks** | E12 |

## User story

As an onboarding specialist, I want files in common encodings to load and identifiers to keep their form, so that an accented name or a leading zero is not a reason to lose data.

## Context

E10 reads UTF-8 only. Spreadsheets also store numbers that are displayed with leading zeros, which a plain read loses.

## Scope

**In scope**
- UTF-8 with or without a byte order mark, UTF-16 with a byte order mark, and Windows-1252 as a fallback.
- Recording the encoding used, and saying so when it was a fallback.
- Excel numbers shown with leading zeros, and whole numbers, kept as displayed.

**Out of scope**
- Other encodings, and repairing text that was already damaged before submission.

## Technical design

- `read_rows` tries, in order: UTF-16 if the file starts with its byte order mark, UTF-8, then Windows-1252. Bytes Windows-1252 does not define, or a NUL character, make the file `unreadable`.
- `submission_file` gains `encoding` (migration `0006`).
- A numeric Excel cell whose number format is only zeros is padded to that width. A number with no fraction is written without `.0` or an exponent.

## Files to create or change

- `src/onboardkit/ingest/read.py`, `load.py`, `submit.py`, `src/onboardkit/cli.py`
- `src/onboardkit/model/tables.py`, migration `0006_file_encoding.py`

## Acceptance criteria

- [ ] The same content in each supported encoding stores the same cells.
- [ ] A Windows-1252 file loads and the output says it was read that way.
- [ ] A binary file is still reported as unreadable.
- [ ] Leading zeros and text-formatted balances are stored as displayed.

## Test plan

- Encoded variants of one file; a workbook with zero-padded and large numbers.

## Risks and notes

- Windows-1252 accepts most byte sequences, so a file in another single-byte encoding loads with wrong accents. The output names the fallback so a person can check. This replaces the E10 behaviour of rejecting such files.
