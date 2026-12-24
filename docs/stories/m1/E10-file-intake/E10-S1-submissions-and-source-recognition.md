# E10-S1: Submissions and source recognition

| | |
|---|---|
| **Epic** | [E10: File intake](../../../epics/m1-ingestion-epics.md#e10-file-intake) |
| **Size** | M |
| **Depends on** | E8-S4 |
| **Blocks** | E10-S2 |

## User story

As an onboarding specialist, I want to submit a folder of a firm's exports and have each file identified, so that I know what was received before anything is loaded.

## Context

Intake starts with a record of what arrived. A submission belongs to one firm, named when it is created (the first guarantee E14 builds on). Each file is recognized as one of the three sources from what is in it, not from its name, and the user can overrule that.

## Scope

**In scope**
- `submission` and `submission_file` tables (migration `0002`).
- Finding the files of a submission folder, hashing them, and recognizing their source.
- A way to state a file's source by hand.

**Out of scope**
- Loading rows (E10-S2), the command line (E10-S3), and finding headers in odd layouts (E11).

## Technical design

- `submission`: id, firm_id, fingerprint. Unique on `(firm_id, fingerprint)`.
- `submission_file`: id, firm_id, submission_id, path (relative, `/` separators), sha256, size_bytes, source_system_id nullable, layout nullable, outcome (`pending`, `loaded`, `unrecognized`, `unreadable`), detail.
- `onboardkit.ingest.files`: every `.csv` and `.xlsx` file under the folder, in sorted order. Other files are listed as `unrecognized` with the reason, never skipped silently.
- A folder that holds a `truth` directory is refused with a message to submit its `exports/` folder: the pipeline never reads the answer key.
- `onboardkit.ingest.recognize` with `layouts.yaml`: each layout names a source kind and the header cells that identify it (custodian account master, custodian positions, CRM contacts, CRM linked accounts, book of business). The cells are looked for in the first 10 rows of each sheet. A file that matches no layout, or more than one source, is `unrecognized`.
- An override maps a relative path to a source kind.
- The fingerprint is a hash of the sorted `(path, sha256, source kind)` list.

## Files to create or change

- `src/onboardkit/ingest/__init__.py`, `files.py`, `recognize.py`, `layouts.yaml`
- `src/onboardkit/model/tables.py`, `src/onboardkit/db/migrations/versions/0002_submissions.py`
- `tests/ingest/`, `docs/data-model.md`, `docs/architecture.md`

## Acceptance criteria

- [ ] All five files of the demo dataset's `exports/` are recognized with the right source and layout, on the `clean` and `nightmare` presets too.
- [ ] Recognition does not depend on file names.
- [ ] A file that matches no layout is listed with a reason, and the others are unaffected.
- [ ] A stated source overrides recognition.
- [ ] A folder containing `truth/` is refused.
- [ ] Migration `0002` upgrades and downgrades cleanly and matches the table definitions.

## Test plan

- Recognition on generated datasets, renamed files, a foreign CSV, an override.
- `db` tests for the migration and the firm-scoped references.

## Risks and notes

- Recognition is deliberately narrow: it knows the three simulated sources. Guessing unknown layouts is out of scope for M1.
