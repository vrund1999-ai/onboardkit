# E25-S1: Record who decided what, when and why

| Epic | Size | Depends on |
|---|---|---|
| [E25: The record of decisions](../../../epics/m3-review-and-audit-epics.md#e25-the-record-of-decisions) | M | E22 |

## User story

As a firm's owner of the data, I want to see who decided what, when and why, and know that nobody rewrote it.

## Scope

- One entry for each mapping proposed by hand, approved or rejected; each match approved or rejected, by number or by hand; and each change of the thresholds. An approval by a mapping threshold is recorded as `threshold`.
- An entry has the time, who, what was done, what it was about, what it replaced and the reason given.
- Decision commands take `--by` (or `ONBOARDKIT_REVIEWER`; else the account) and `--why`.
- `onboardkit history` lists a firm's entries, optionally those naming one thing.
- Entries are written with the change, and the database refuses to change or delete one.

**Out of scope**

- What a merge threshold applies (E25-S2). Proving who someone is (M6).

## Technical design

- Table `decision_log`, with a trigger that refuses updates and deletes. New migration.
- An entry names things as a person would (file, row, slot), so it reads the same after a rebuild.

## Files to create or change

- `src/onboardkit/model/log.py`, `matching/decide.py`, `mapping/store.py`, `model/thresholds.py`, `cli.py`, a migration

## Acceptance criteria

- [ ] Each decision listed in the scope adds an entry with time, who, action, subject, replaced value and reason.
- [ ] A refused decision adds nothing.
- [ ] An entry cannot be changed or deleted.
- [ ] `history` shows the entries in order, and can be narrowed to one thing.

## Test plan

Database tests on the sample dataset.
