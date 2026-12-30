# E22-S2: Apply approved matches to the model

| Epic | Size | Depends on |
|---|---|---|
| [E22: Confidence, approval and applying](../../../epics/m2-mapping-and-matching-epics.md#e22-confidence-approval-and-applying) | L | E22-S1 |

## User story

As an operations person, I want an approved match to show in the model, so that one person is one client.

## Scope

- Two CRM contacts approved as one person become one client, which keeps every contact id as an alias and every source record.
- An approved match between a CRM contact and a custodian owner adds the client as an owner of the account, citing that row.
- A book adult can be approved as a contact, but adds no ownership: being named on a household line does not say that the adult owns that row's account.
- Rejecting the decision and applying again takes the merge apart.
- People joined through several approvals are not joined when any two of them were rejected.

**Out of scope**

- Households. Those of the book of business are not model households, so joining them needs its own story; their decisions are recorded and left unapplied.
- Creating a client from a mention no CRM contact stands behind.

## Technical design

- Applied while the model is built from the submission, so that taking a decision back is a rebuild.
- `onboardkit merge apply` rebuilds the model of the submission it came from.

## Files to create or change

- `src/onboardkit/standardize/build.py`, `standardize/apply.py`, `matching/decide.py`, `cli.py`
- `tests/matching/test_apply.py`

## Acceptance criteria

- [ ] Two approved contacts are one client with both ids, and every source record is still there.
- [ ] An approved contact and owner make the client an owner of the account, traced to the row.
- [ ] An approved book adult makes nobody an owner.
- [ ] Rejecting and applying again gives the model as it was before.
- [ ] An undecided or rejected pair changes nothing.

## Test plan

Database tests on the sample dataset.
