# E31-S1: See how far a firm's review is

| Epic | Size | Depends on |
|---|---|---|
| [E31: Progress and tracing](../../../epics/m3-review-and-audit-epics.md#e31-progress-and-tracing) | S | E26, E28 |

## User story

As a lead, I want to see in one place what is resolved, what remains and what blocks completion.

## Scope

- `review progress` and `GET /firms/{firm}/progress`, for the firm's latest submission: person pairs approved, rejected, applied by threshold and waiting; files waiting for a mapping; open disagreements.
- What blocks completion is listed: files waiting, submission not standardized or not matched, pairs waiting, open disagreements. With none, the review is complete.
- Household pairs are not counted, as they are not in the queue: deciding them changes nothing in the model.

## Acceptance criteria

- [ ] The counts add up to the pairs that are matched or uncertain, and follow each decision.
- [ ] Each thing that blocks completion is named, and the review is complete only when nothing does.

## Test plan

Database tests on the sample dataset.
