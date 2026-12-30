# E19-S1: Map a file by hand, approve it and load it

| Epic | Size | Depends on |
|---|---|---|
| [E19: Column mapping suggestions](../../../epics/m2-mapping-and-matching-epics.md#e19-column-mapping-suggestions) | L | E17 |

## User story

As an operations person, I want to say what the columns of an unfamiliar file mean, check it, and have the file read like a known one.

## Context

A mapping suggested by the service needs a place to be stored, approved and applied, and the product must work with the service off. So that path comes first.

## Scope

- A mapping names a known layout and, for every column of the file, the column of that layout it stands for, or nothing.
- `onboardkit mapping show <submission> --firm NAME` lists the files no layout matched; with `--file` it prints the file's mapping with example values, to edit.
- `mapping set` proposes a mapping from a file, `mapping approve` applies it, `mapping reject` turns it down.
- After approval, `standardize`, `match`, `trace`, `report` and `score` read the file by the layout's column names.

**Out of scope**

- Suggestions (E19-S2).
- Thresholds and applying without a person (E22).
- Layouts that are not one of the known ones, and finding a header row in them.
- Files submitted without saying their source: their rows are not stored.

## Technical design

- Table `column_mapping`, firm scoped, one row per proposal; earlier ones are kept as `superseded`. New migration.
- The stored rows keep the file's headers. Reading translates them through the approved mapping (`ingest/mapped.py`).
- Approval marks each row's role and fills blocks down, as intake does for a known layout.
- The header row of an unmatched file is its first row with three or more cells.

## Files to create or change

- `src/onboardkit/mapping/`, `src/onboardkit/ingest/mapped.py`, `ingest/records.py`
- `src/onboardkit/evaluate/answers.py`, `evaluate/values.py`: find key columns by meaning and by the file's header
- `src/onboardkit/cli.py`, `model/tables.py`, a migration
- `tests/mapping/`

## Acceptance criteria

- [ ] A proposed mapping changes nothing until it is approved.
- [ ] The `unfamiliar` sample, mapped as its key says and approved, standardizes with the same scores as the known dataset of the same seed.
- [ ] A mapping that leaves a column unsaid, names a column the layout lacks, maps two columns to one, or misses a column the layout needs is refused.
- [ ] Every command works with the AI service off.

## Test plan

Database tests from datasets generated in the test; the firm separation walk covers the new commands.
