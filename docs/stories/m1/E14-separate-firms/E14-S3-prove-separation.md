# E14-S3: Prove two firms stay apart

| Epic | Size | Depends on |
|---|---|---|
| [E14: Separate firms](../../../epics/m1-ingestion-epics.md#e14-separate-firms) | S | E14-S1, E14-S2 |

## User story

As an owner of the product, I want a test that fails if one firm's data reaches another's results, so that separation stays true as features are added.

## Context

Every table carries `firm_id`, references between them include it, and single commands are tested for another firm's ids. Nothing checks all of it at once.

## Scope

- One end-to-end test with two fictional firms from different seeds.
- A check of the schema itself.

**Out of scope:** user accounts, logins and permissions.

## Technical design

Load and standardize both firms, and record each firm's results from every command that reads data. Do the second firm again and compare the first's, unchanged. From the table definitions, assert that every table but `firm` has `firm_id` and every reference between them includes it, so a new table cannot skip the rule.

## Files to create or change

Tests only.

## Acceptance criteria

- [ ] Nothing of one firm appears in any command's output for the other.
- [ ] Rebuilding one leaves every row of the other as it was.
- [ ] A table without firm scoping fails the build.

## Test plan

As described; new commands (E13) are added to the list it walks.

## Risks and notes

The comparison must cover commands added later, so it should fail when a command is not listed.
