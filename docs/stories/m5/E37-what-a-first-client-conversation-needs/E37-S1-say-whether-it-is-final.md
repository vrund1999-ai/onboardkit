# E37-S1: Say whether it is final

| Epic | Size | Depends on |
|---|---|---|
| [E37: What a first client conversation needs](../../../epics/m5-client-ready-reporting-epics.md#e37-what-a-first-client-conversation-needs) | S | E36, E31 |

## User story

As an advisor, I want to see at once whether the figures are final, so that I do not show a draft as final.

## Scope

- While anything waits (a mapping, standardizing, matching, a person pair, a disagreement), every sheet starts with a draft banner saying what, and printed pages carry it in their header.
- Otherwise the sheet says nothing waits for review, and for which submission.
- It does not check that approved decisions were applied to the model; `merge apply` or `standardize` does that.

## Acceptance criteria

- [ ] A workbook with pending items says so on every sheet.
- [ ] One without says which submission it covers.

## Test plan

Unit tests of the banner and wording; a database test on the sample dataset.
