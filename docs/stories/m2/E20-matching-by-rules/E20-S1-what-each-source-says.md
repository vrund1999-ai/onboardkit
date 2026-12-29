# E20-S1: Gather what each source says about each person and household

| Epic | Size | Depends on |
|---|---|---|
| [E20: Matching by rules](../../../epics/m2-mapping-and-matching-epics.md#e20-matching-by-rules) | M | M1 |

## User story

As the matching step, I want every mention of a person or household with its facts, so that records M1 never joined can be compared.

## Context

The model holds only what exact keys gave: clients and households come from the CRM alone (`standardize/build.py`). The custodian's `Owner 1`, `Owner 2`, `Mail Addr` and `TIN Last4`, and the book's `Household` text, are standardized on their rows but are not entities. Matching has to start from those rows.

## Scope

- A mention: a person or household as one row states it, with the source record and columns it came from.
- People from CRM contacts and custodian owners; households from CRM household ids and book household names; the accounts each is tied to.
- A book household text such as `Bradley, Dakota & Mary` is split into its people.

**Out of scope**

- Comparing mentions (E20-S2).
- Guessing whose `TIN Last4` it is when a row does not say.

## Technical design

- `matching/mentions.py` reads `source_record.standardized` and returns typed mentions. It stores nothing.
- A mention is identified by source record id and slot (`owner 1`), which survive a rebuild of the model.
- A CRM account link row names nobody, so it is not a mention of its own: it adds its account to the contact's mention, which records the row.
- A link row whose contact is not in the CRM contacts is kept as a mention with no name.
- The address and tax id of an account with two owners are on both mentions, marked as shared.
- Splitting household texts is in `matching/households.py`.
- A household text that does not split cleanly is kept whole and marked as such.
- Account numbers are already put in one form by M1, so equal numbers are one account.

## Files to create or change

- `src/onboardkit/matching/__init__.py`, `mentions.py`
- `tests/matching/test_mentions.py`

## Acceptance criteria

- [ ] Every data row of the answer key that names a person has a mention for that row.
- [ ] Every fact of a mention cites a cell.
- [ ] A row whose name cannot be read is kept and marked, not dropped.
- [ ] `matching/` does not import the answer key (the import guard covers it).

## Test plan

Unit tests for splitting household texts; a database test on the sample dataset against the rows in `entity_matches.csv`.

## Risks and notes

- Household texts are the messiest input. Splitting must prefer keeping the whole text over inventing a person.
