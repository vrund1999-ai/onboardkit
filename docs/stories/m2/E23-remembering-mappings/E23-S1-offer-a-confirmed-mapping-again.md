# E23-S1: Offer a confirmed mapping again

| Epic | Size | Depends on |
|---|---|---|
| [E23: Remembering confirmed mappings](../../../epics/m2-mapping-and-matching-epics.md#e23-remembering-confirmed-mappings) | M | E19, E22-S3 |

## User story

As a person mapping files, I want a question I have answered to stay answered.

## Scope

- `mapping suggest` first looks for a mapping a person approved for a file of the same shape: the same kind of source and the same set of column headers, in any order. It offers that mapping without asking the AI service, so it works with the service off.
- Mappings are offered across firms. Only the layout and what each header stands for are carried over: never a value, a reason, a file name, a firm's name or a merge.
- Only a person's approval is remembered, not one a threshold made. Where approvals differ, the newest wins, so correcting a file's mapping corrects what is offered next.
- An offered mapping is a proposal like any other. A person confirmed it, so it has confidence 1: a firm that has set a mapping threshold approves it at once, and otherwise it waits.
- A remembered mapping that was rejected for a file is not offered for that file again; the service is asked instead.

**Out of scope**

- Learning from merge decisions.
- Headers that are only similar.

## Technical design

- No new table: the approved rows of `column_mapping` are the memory. A migration adds the origin `remembered`.
- This is the one place that reads across firms. It selects the layout and the columns, nothing else.

## Files to create or change

- `src/onboardkit/mapping/store.py`, `mapping/suggest.py`, `cli.py`, `model/tables.py`, a migration

## Acceptance criteria

- [ ] A second submission of an unfamiliar layout is mapped with no service call and no new answers, for the same firm or another.
- [ ] Nothing of the first firm but the layout and the meaning of each header reaches the second.
- [ ] With no mapping threshold set, an offered mapping changes nothing until it is approved.
- [ ] A mapping approved only by a threshold is not remembered.
- [ ] A file whose headers differ at all is not offered a mapping.
- [ ] A rejected remembered mapping is not offered for that file again.

## Test plan

Database tests on unfamiliar sample datasets.
