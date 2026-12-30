# E22-S3: Set what may be applied without asking

| Epic | Size | Depends on |
|---|---|---|
| [E22: Confidence, approval and applying](../../../epics/m2-mapping-and-matching-epics.md#e22-confidence-approval-and-applying) | M | E22-S2, E19 |

## User story

As a firm's owner of the data, I want to choose how sure a suggestion must be before it is applied without me.

## Scope

- Two thresholds per firm, one for column mappings and one for merges, set and shown from the command line.
- Both are unset at first: nothing is applied automatically. A merge threshold cannot be set below the mapping threshold, or without one being set.
- A match the rules make at or above the merge threshold is applied like an approved one; a rejection still wins. A match the rules kept out of a group, because another record conflicts, is never applied without a person, however sure.
- A mapping every column of which is at or above the mapping threshold is approved when it is suggested.
- The service's opinion on a pair never applies anything by itself.

**Out of scope**

- Choosing default values (E24).

## Technical design

- Table `firm_setting`. New migration.
- What applied a merge or approved a mapping (a person or a threshold) can be told apart.

## Files to create or change

- `src/onboardkit/matching/decide.py`, `mapping/store.py`, `standardize/build.py`, `cli.py`, `model/tables.py`, a migration

## Acceptance criteria

- [ ] With no thresholds set, nothing is merged or approved without a person, and a test proves it.
- [ ] With a merge threshold, no pair below it is merged without an approval, and a test proves it.
- [ ] A match kept out of a group by a conflict is not applied automatically.
- [ ] A rejected pair stays apart whatever the threshold.

## Test plan

Database tests on the sample dataset.
