# E12-S2: Identifiers and categories

| Epic | Size | Depends on |
|---|---|---|
| [E12: Standardized values](../../../epics/m1-ingestion-epics.md#e12-standardized-values) | M | E11 |

## User story

As an onboarding analyst, I want the same account and the same category to be written the same way, so that records from different sources can be lined up.

## Context

Account numbers appear as `MC238781`, `MC-238781`, `MC 238781`, `MC238-781`, `mc238781`, with a trailing space, or with leading zeros dropped (`MC6924` for `MC006924`). Account types are `IND`, `Individual Brokerage` and `Indiv`; status is upper-cased by the custodian.

## Scope

- Canonical account numbers, contact ids and household ids.
- One vocabulary for account type, account status, household role and asset class.

**Out of scope:** matching accounts that have different numbers.

## Technical design

`onboardkit.standardize.identifiers` and `.categories`; code lists in `categories.yaml`.

Account number: remove spaces and hyphens, upper-case. The custodian's format is the reference: when a submission's custodian numbers all share one prefix, the longest digit count among them is the width, and a shorter number with that prefix is zero-padded and flagged `padded`. Without that evidence nothing is padded. (Corrected during implementation: the first wording required one digit count, which never holds when the custodian's own numbers have lost zeros.)

Keys (`contact_id`, `household_id`): trim and upper-case.

Categories: an exact, case-insensitive lookup. An unknown text gives no value and `unknown_category`. The book's `IRA` covers both traditional and rollover accounts, so it becomes `ira` with `imprecise`.

## Files to create or change

`src/onboardkit/standardize/{identifiers,categories}.py`, `categories.yaml`, tests.

## Acceptance criteria

- [ ] Every account-number variant the generator can produce gives the true number.
- [ ] Every type, status, role and asset class code of the three sources maps to the vocabulary.
- [ ] A short number is padded only with custodian evidence, and is flagged.
- [ ] An unknown code is flagged, not passed through as if it were known.

## Test plan

Table-driven tests, plus the generator's variant functions as in E12-S1.

## Risks and notes

Account types and statuses are not named in the epic's list. They are included because "the same kind of fact looks the same" covers them.
