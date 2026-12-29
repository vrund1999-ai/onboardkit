# E16-S2: Score the standardized values

| Epic | Size | Depends on |
|---|---|---|
| [E16: Measured against the answer key](../../../epics/m1-ingestion-epics.md#e16-measured-against-the-answer-key) | L | E16-S1 |

## User story

As a developer, I want each standardized value marked right or wrong, so that the quality of the pipeline is a number.

## Context

The pipeline can only be as right as its source. A typo or a stale balance in an export is read faithfully and still differs from the truth. A score that counts it against the pipeline hides the pipeline's own mistakes among the source's.

## Scope

Every cell the pipeline standardizes, in a column the column key maps to a fact, gets one outcome:

| Outcome | Meaning |
|---|---|
| Correct | Says what the truth says, flagged or not |
| Flagged | Differs, or could not be read, and the pipeline said it needs a person |
| Source differs | Differs, not flagged, and the answer key records that the source says something else |
| **Wrong** | Differs, not flagged, and nothing in the answer key explains it: the pipeline's mistake |

- Counts by outcome, source and column; every wrong value listed with its cell.
- A lost value (the source states it, nothing was read) counts as wrong.

**Out of scope:** suggestions for mapping and matching (M2); choosing between sources (M4).

## Technical design

The expected value is the truth value in the form the pipeline writes it. Differences that are the source's own way of writing, on every dataset including `clean`, are correct, and each is a written rule:

- The book of business writes `IRA` for a traditional or rollover IRA, so `ira` is correct there.
- Its household label (`Smith, John & Jane`) is compared with a label built from the members.
- Case is ignored where the source writes in capitals.
- A date with no century or a day and month that could be swapped is correct if read right.

A value is "source differs" only when it reads what the source was made to say, so a misread cannot hide behind a recorded change. That is taken from `mess_events.jsonl` (changes to what is said). The book's own rounded and stale balances are worked out again as the generator did, from the truth and the manifest: `discrepancies.csv` records them only when another source states the account too. The key records no new household name or role for a split or duplicated household, so there the cell is taken as written. A listing the firm no longer holds has no true account, so its account cells are counted as not scored. A change of format only (`format_variant`) never excuses a value: reading formats is the pipeline's job. A swapped day and month is recorded as a format change and often cannot be undone, so the pipeline has to flag it; unflagged, it counts as wrong.

## Files to create or change

`evaluate/`, `cli.py`, tests, `docs/getting-started.md`.

## Acceptance criteria

- [ ] Every standardized cell with a truth value has exactly one outcome, and the rest are counted.
- [ ] The `clean` sample dataset has no flagged-and-different, source-differs or wrong value.
- [ ] A standardized value altered in the database is reported as wrong, with its cell.
- [ ] A change of format alone never counts as "source differs".
- [ ] Each rule for a source's own way of writing has a test.

## Test plan

Unit tests per rule and outcome; database tests on the three sample datasets, checking that the outcome counts add up to the number of cells.

## Risks and notes

The first run is likely to show wrong values. Small fixes go in this story; anything larger becomes its own story, and the score records it honestly until then. A rule is only added for something the source does on clean data, never to hide a wrong value.
