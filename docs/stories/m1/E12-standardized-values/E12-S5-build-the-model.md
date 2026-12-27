# E12-S5: Build the model from standardized rows

| Epic | Size | Depends on |
|---|---|---|
| [E12: Standardized values](../../../epics/m1-ingestion-epics.md#e12-standardized-values) | L | E12-S4 |

## User story

As an onboarding analyst, I want households, clients, accounts, balances and holdings that hold clean values, so that the next steps work on the model and not on files.

## Context

The [common model](../../../data-model.md) has tables that nothing fills yet. No other epic covers filling them, and lineage (E13) needs them.

## Scope

- Create entities from the standardized rows of one submission, with aliases and `value_origin` links.
- Run as part of `onboardkit standardize`.

**Out of scope:** matching people or households by name (M2); choosing between sources' balances (M4).

## Technical design

Only exact keys connect rows. There is no matching by name.

| Entity | Created from | Key |
|---|---|---|
| Household, Client | CRM contacts | `household_id`, `contact_id` |
| Account | custodian, CRM linked accounts, book | canonical account number |
| Ownership | CRM linked accounts | contact id and account number |
| Balance | custodian and book, one per source | account and source |
| Security, Holding | custodian positions | symbol; account and security |

When sources disagree about an account's type, status or open date, the custodian wins, then the CRM, then the book; `value_origin` records only the value used. Balances are never merged.

Book household names and custodian owner names create nothing, because there is no key to attach them by. A row without the key it needs creates nothing and is listed. Building replaces the firm's model entities with those of the given submission, in one transaction.

## Files to create or change

`src/onboardkit/standardize/build.py`, `cli.py`, tests, `docs/data-model.md`.

## Acceptance criteria

- [ ] For the `clean` demo dataset, accounts, clients, balances and holdings match the truth by number and value.
- [ ] One account per canonical number, with one balance for each source that reports it.
- [ ] Every stored fact has a `value_origin` row pointing at its source record.
- [ ] Building twice leaves the same entities.
- [ ] Nothing of one firm is touched when another is built.

## Test plan

Database tests against the truth for `clean`, and invariants for the other presets.

## Risks and notes

Replacing a firm's entities is acceptable while nothing else is stored on them. Once M3 adds human review, rebuilding must keep reviewed decisions.
