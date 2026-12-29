# E16-S3: Record the scores and fail the build on a change

| Epic | Size | Depends on |
|---|---|---|
| [E16: Measured against the answer key](../../../epics/m1-ingestion-epics.md#e16-measured-against-the-answer-key) | M | E16-S2 |

## User story

As a developer, I want the scores written down and checked on every change, so that a regression fails the build.

## Context

M1's exit criteria ask for recorded scores guarded by automated tests. The dataset checksums already work this way: recorded in a file, compared by a test, rewritten only on purpose by a script.

## Scope

- Recorded counts (rows lost, facts misplaced, values by outcome, source and column) for the `clean`, `typical` and `nightmare` sample datasets and the demo dataset, all at seed 42.
- A test that fails when a score differs from its record, saying what moved.
- A script that rewrites the record.
- A short page giving the current scores in plain words.

**Out of scope:** trends over time; dashboards.

## Technical design

Counts are exact integers, so an improvement also fails until it is recorded: the record then always says what the code does, and every change to it shows in a review. Records are keyed by generator version. The demo test is marked `slow`. The tests need the database, so CI runs them on Linux only, as it does every database test.

## Files to create or change

`evaluate/`, `scripts/update_expected_scores.py`, `tests/evaluate/`, `docs/`.

## Acceptance criteria

- [ ] Scores for the four datasets are recorded in the repository.
- [ ] A change to any score fails a test that runs in CI and names what changed.
- [ ] The `clean` score is perfect: nothing lost, misplaced, wrong or different.
- [ ] The update script reproduces the recorded file.

## Test plan

The guard test; a test that it fails on an altered record; two runs of the script compared.

## Risks and notes

CI test jobs are limited to 15 minutes. If the demo score does not fit comfortably, say so and agree a different home for it rather than dropping it quietly.
