# E17-S1: Renamed and reordered columns

| Epic | Size | Depends on |
|---|---|---|
| [E17: Unfamiliar files in the test data](../../../epics/m2-mapping-and-matching-epics.md#e17-unfamiliar-files-in-the-test-data) | M | M1 |

## User story

As someone building the mapping step, I want exports whose headers the product has not seen, so that suggestions can be tried on files where the answer is not already built in.

## Context

Every generated dataset uses the headers of the source profiles in `datagen/sources/`, and intake recognizes them from `ingest/layouts.yaml`. The column key (`truth/column_mappings.csv`) is derived from the profiles, so a profile changed before anything is written gives a key that is right by construction.

## Scope

- A generator setting with two levels: `believable` (for example `Acct #` to `Account No.`, `first_name` to `Given Name`) and `unclear` (for example `AN`, `Fld3`, `Amt`).
- Every column of every table may be renamed; the column order is shuffled.
- No layout in `layouts.yaml` recognizes any file written with the setting on.
- The column key states the concept of each column under its new header and position.
- With the setting off, output is byte for byte what it is today and dataset ids do not change.

**Out of scope**

- Extra columns (E17-S2) and the command line option (E17-S3).
- Renaming sheets or files, moving the header row, new kinds of source.

## Technical design

- `DatasetConfig` gets an optional `unfamiliar` section (`level`). When it is absent it is left out of `canonical_json` and of the manifest, so existing hashes and manifests do not move.
- `datagen/unfamiliar.py` holds the header variants for each concept and level (a YAML table) and one function: a `SourceProfile` in, a new `SourceProfile` out. Choices are seeded: a header by source and concept, so a source names a concept the same way in all its tables; a column order by source and file, so the sheets of a workbook agree.
- The function is applied where the exporters are built, so writers, provenance and the column key all see the same profile.
- Variants of one concept within a table stay distinct (`Owner 1`, `Owner 2`).
- A test asserts that every level renames at least one identifying header of every layout.

## Files to create or change

- `src/onboardkit/datagen/unfamiliar.py`, `unfamiliar.yaml`
- `src/onboardkit/datagen/config.py`, `pipeline.py`, `sources/`
- `tests/datagen/test_unfamiliar.py`

## Acceptance criteria

- [ ] At both levels, `onboardkit ingest` reports every file as unrecognized.
- [ ] The existing column key check passes on an unfamiliar dataset.
- [ ] Every concept in every profile has at least one variant at each level.
- [ ] The recorded checksums of the standard datasets are unchanged.
- [ ] The same seed and level give identical files twice.

## Test plan

Unit tests of the profile transform; a generated unfamiliar sample checked by the dataset validator and by recognition; determinism by comparing two runs.

## Risks and notes

- Positions shift with reordering; anything that finds a column by position would break. The answer key checks find columns by header.
