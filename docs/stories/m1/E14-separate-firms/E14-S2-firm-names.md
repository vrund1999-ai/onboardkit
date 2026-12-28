# E14-S2: One name, one firm

| Epic | Size | Depends on |
|---|---|---|
| [E14: Separate firms](../../../epics/m1-ingestion-epics.md#e14-separate-firms) | S | E10 |

## User story

As an onboarding analyst, I want a typing slip in a firm's name not to create a second firm, so that a firm's data stays together.

## Context

Firm names are compared exactly, after trimming. `First Example` and `first example` are two firms today, and nothing says a new one was created.

## Scope

- Compare names ignoring case and repeated spaces; keep the first spelling.
- Say when `ingest` creates a new firm.
- `onboardkit firms list`.

**Out of scope:** renaming, merging or deleting firms; spelling correction.

## Technical design

A unique index on the normalized name (migration). If a database already holds two names that now collide, the migration stops and names them; it does not merge anything.

## Files to create or change

`model/tables.py`, a migration, `ingest/submit.py`, `cli.py`, tests, `docs/getting-started.md`.

## Acceptance criteria

- [ ] Any casing or spacing of a name reaches the same firm, in every command.
- [ ] `ingest` says when it created a firm.
- [ ] `firms list` shows each firm once, with its number of submissions.

## Test plan

Command tests against the database.

## Risks and notes

Two real firms whose names differ only in case cannot both exist.
