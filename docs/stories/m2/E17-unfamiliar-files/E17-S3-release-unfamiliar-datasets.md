# E17-S3: Generate unfamiliar datasets and release them

| Epic | Size | Depends on |
|---|---|---|
| [E17: Unfamiliar files in the test data](../../../epics/m2-mapping-and-matching-epics.md#e17-unfamiliar-files-in-the-test-data) | S | E17-S2 |

## User story

As a person trying the product, I want one command for an unfamiliar firm, so that I can see what happens to files it does not know.

## Context

New generator behaviour follows the versioning rules in `docs/datagen-changelog.md`.

## Scope

- `onboardkit-gen generate ... --unfamiliar believable|unclear`.
- A third standard dataset, `unfamiliar` (sample size, `typical`, seed 42, `believable`), with recorded checksums.
- Generator version 0.4.0, a changelog entry and the generator documentation.

**Out of scope**

- Scoring suggestions on it (E24).

## Technical design

- The dataset id of an unfamiliar dataset includes its settings through the config hash.
- Re-record checksums and scores under 0.4.0 with `scripts/update_expected_checksums.py` and `scripts/update_expected_scores.py`; the hashes of `sample` and `demo` must equal those of 0.3.0.

## Files to create or change

- `src/onboardkit/datagen/cli.py`, `standard.py`, `__init__.py`
- `docs/datagen-changelog.md`, `README.md`, `docs/getting-started.md`
- `tests/datagen/expected/standard_datasets.json`, `tests/evaluate/expected/scores.json`

## Acceptance criteria

- [ ] The command writes a dataset that `ingest` does not recognize and whose key covers every column.
- [ ] `sample` and `demo` hashes are identical to the previous version's.
- [ ] The third standard dataset is checked in CI on Linux and Windows.
- [ ] An unknown level is refused with the valid ones named.

## Test plan

Command line tests; the standard dataset checksum tests.

## Risks and notes

- The scores are recorded per generator version, so they need re-recording although no score changes.
