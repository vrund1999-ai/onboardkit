# E16-S1: Check rows and lineage against the answer key

| Epic | Size | Depends on |
|---|---|---|
| [E16: Measured against the answer key](../../../epics/m1-ingestion-epics.md#e16-measured-against-the-answer-key) | M | E13, E15 |

## User story

As a developer, I want every exported row and every stored fact checked against what the generator says it wrote, so that a lost row or a fact on the wrong thing is found.

## Context

`truth/provenance.csv` records, for every exported data row, its file, sheet and row number and the true people, household, account, holding and security it stands for. The pipeline records where every value came from (E13). Nothing compares the two. The pipeline must never read `truth/`.

## Scope

- A command, `onboardkit score SUBMISSION DATASET_DIR --firm NAME`, for a submission that has been standardized. It refuses a dataset whose exports are not the files that were submitted (by checksum).
- Rows: every row in the answer key is found, as data or as deliberately ignored (the archive sheet). Anything else is a **lost row**.
- Lineage: every fact in the model cites a row that, by the answer key, stands for the thing the fact is on. One that does not is **misplaced**.
- Every data row the pipeline read that the answer key does not have is listed.

**Out of scope:** judging the values themselves (E16-S2); whether two records are the same person (M2).

## Technical design

A new package, `onboardkit/evaluate/`, is the only code that reads `truth/`. A test walks the imports and fails if `ingest`, `standardize`, `lineage`, `model` or `report` import it. Position rows name only their holding, so their account and security come from the truth firm.

One true person or household can rightly appear as two in the model (a duplicate contact, a split household). Merging them is M2, so it is not an error here.

## Files to create or change

`evaluate/`, `cli.py`, tests, `docs/getting-started.md`, `docs/architecture.md`.

## Acceptance criteria

- [ ] On the `clean`, `typical` and `nightmare` sample datasets, no row is lost and no fact is misplaced.
- [ ] A row removed from the loaded data, or an origin moved to another row, is caught.
- [ ] A submission of other files than the dataset's is refused.
- [ ] No pipeline package imports the evaluation code.

## Test plan

Database tests on the sample datasets; tests that damage the loaded data and expect the finding; the import test.

## Risks and notes

The check may find real lineage defects. Those are fixed in this story or raised as their own, not excused in the check.
