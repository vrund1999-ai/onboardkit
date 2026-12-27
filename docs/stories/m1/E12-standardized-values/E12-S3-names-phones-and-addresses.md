# E12-S3: Names, phones, and addresses

| Epic | Size | Depends on |
|---|---|---|
| [E12: Standardized values](../../../epics/m1-ingestion-epics.md#e12-standardized-values) | M | E11 |

## User story

As an onboarding analyst, I want names, phone numbers and addresses in consistent parts, so that the next step can compare people.

## Context

The custodian writes owners as `ARNOLD, WESLEY V` and the address on one line. The CRM has separate columns. The book writes households as `Church, Monica & Scott`. States are sometimes spelled out, and the CRM mixes phone styles.

## Scope

- Name parts (first, middle, last, suffix) from separate columns and from `LAST, FIRST M SUFFIX` text.
- Phone numbers, states, postal codes, and one-line addresses split into street, city, state, postal code.

**Out of scope:** nicknames, initials, typos, maiden names and swapped first and last names. Deciding those needs matching (M2). Household names are trimmed but not split.

## Technical design

Case is changed only when a whole value is upper case or lower case; mixed case is kept as written. Surrounding and repeated spaces are removed, as is a trailing full stop on a name that is not a suffix or an initial. Re-casing handles apostrophes and hyphens, and flags `recased` for `Mc` names, where the right casing cannot be known.

Phone: ten digits, optionally preceded by 1, become `(nnn) nnn-nnnn`; anything else is flagged. State: two-letter code from the code or full name. Postal code: five digits, or five plus four. One-line address: `street, city, ST postal`; other shapes are flagged and left whole.

## Files to create or change

`src/onboardkit/standardize/{names,contact}.py`, tests.

## Acceptance criteria

- [ ] Every phone and state variant the generator can produce gives the true value.
- [ ] Every custodian owner name and address in the demo data splits into parts that match the truth, or is flagged.
- [ ] Case and whitespace variants from the `names` mess type give the true name, or are flagged.
- [ ] A mixed-case name is never re-cased.

## Test plan

Table-driven tests, plus a comparison with the truth for the demo data.

## Risks and notes

Some `names` mess is deliberately left in place. E16 must count it as a matching problem, not a standardization error.
