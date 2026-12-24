# E10-S3: The ingest command and submission results

| | |
|---|---|
| **Epic** | [E10: File intake](../../../epics/m1-ingestion-epics.md#e10-file-intake) |
| **Size** | M |
| **Depends on** | E10-S2 |
| **Blocks** | E11, E14, E15 |

## User story

As an onboarding specialist, I want one command that submits a firm's exports and shows what happened to each file, so that I can trust nothing was missed and safely run it again.

## Context

This is the single entry point of the epic. The logic stays in `onboardkit.ingest`; the command only parses arguments and prints, so a later API can call the same code.

## Scope

**In scope**
- `onboardkit ingest <folder> --firm NAME [--source PATH=KIND]`.
- `onboardkit submissions list --firm NAME` and `onboardkit submissions show ID --firm NAME`.
- Repeating a submission changes nothing.

**Out of scope**
- The full intake quality report (E15).

## Technical design

- The firm is created on first use. `--firm` is always required: no command shows data without naming the firm.
- The output lists each file with its source, outcome, and row count, then totals.
- Submitting the same firm, files, and overrides again reports the existing submission and writes nothing. Changed content is a new submission; earlier ones are kept.
- A submission is written in one database transaction, with a savepoint per file.
- Exit codes: `0` when every file loaded, `1` for database and submission errors, `2` for a wrong command line (the usual Typer code), `3` when the submission was stored but some file was unrecognized or unreadable. (Changed during implementation: `2` was first given to partial loads, which would have been indistinguishable from a usage error.)

## Files to create or change

- `src/onboardkit/ingest/submit.py`, `src/onboardkit/cli.py`
- `tests/ingest/`, `docs/getting-started.md`

## Acceptance criteria

- [ ] The demo dataset's `exports/` folder is submitted in one command and every file is accounted for.
- [ ] A file that cannot be read is reported clearly, the rest still loads, and the exit code is `3`.
- [ ] Running the same command twice adds no rows and says the submission already exists.
- [ ] Two firms can submit the same folder, and each sees only its own submission.
- [ ] The getting started guide shows the command.

## Test plan

- `db` tests of the command: success, partial failure, repeat, two firms, unknown id, another firm's id.

## Risks and notes

- A firm name that differs only in spelling creates a second firm. That is visible in the output; managing firms belongs to E14.
