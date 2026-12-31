# E35-S4: List the people and households a source lacks

| Epic | Size | Depends on |
|---|---|---|
| [E35: The rest of the comparisons](../../../epics/m4-reconciliation-and-exceptions-epics.md#e35-the-rest-of-the-comparisons) | M | E35-S3 |

## User story

As a lead, I want to see people and households one source holds and another lacks.

## Scope

- A person the custodian names as an owner, whom no CRM link and no contact's name accounts for, is missing from the CRM.
- A household is missing from the CRM when no contact is known for its accounts or their mailing address, and from the book when the book lists none of its accounts.
- Names are matched loosely: a typing slip, an initial, a shortened first name, or first and last swapped is the same person. Other nicknames are not known, so some are reported that the CRM does have.
- A person who owns no account cannot be seen in account data.
- They are listed as exceptions; they do not count against an account in `reconcile health`.

## Acceptance criteria

- [ ] Every person and household entry of the typical sample datasets is found, with the gaps on larger ones measured.
- [ ] `score-exceptions` leaves nothing not looked for.

## Test plan

Unit tests of the comparison; `score-exceptions` against synthetic answer keys.
