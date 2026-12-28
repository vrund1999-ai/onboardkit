# E14-S1: One rebuild of a firm at a time

| Epic | Size | Depends on |
|---|---|---|
| [E14: Separate firms](../../../epics/m1-ingestion-epics.md#e14-separate-firms) | S | E12 |

## User story

As an onboarding analyst, I want two runs for one firm never to mix, so that the model is never stored twice.

## Context

Reproduced on `main` after E12-S5: two submissions of one firm, holding CRM contacts only, standardized with overlapping transactions, stored 602 households and 1149 clients where one build gives 301 and at most 575. With account files, the unique account number would be expected to fail the second run with an unhandled error instead.

## Scope

- Make runs that change one firm's model wait for each other.

**Out of scope:** parallel loading of one firm.

## Technical design

`standardize` locks the firm's row (`SELECT ... FOR NO KEY UPDATE`, which does not hold up a submission being ingested) before reading the submission's files. The second run waits, then replaces the first's model. Other firms are not held up.

## Files to create or change

`standardize/apply.py`, tests.

## Acceptance criteria

- [ ] Two overlapping runs on two submissions of one firm leave the model of exactly one of them.
- [ ] Neither run fails.
- [ ] A run for another firm does not wait.

## Test plan

A database test with two connections that forces the overlap.

## Risks and notes

This is a defect fix; it is worth doing first, ahead of E13.
