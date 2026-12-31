# E24-S1: Score the rules' matches, and what a merge threshold would let through

| Epic | Size | Depends on |
|---|---|---|
| [E24: Measuring suggestion quality](../../../epics/m2-mapping-and-matching-epics.md#e24-measuring-suggestion-quality) | M | E20-S3, E22-S3 |

## User story

As a person choosing a threshold, I want to know how much a threshold would let through at each confidence and how much of it would be wrong.

## Scope

- For the rules' matches a merge threshold can apply (those they grouped), count pairs, wrong pairs and pairs the key cannot judge at each confidence.
- `score-matches` shows, for each confidence, what a person merge threshold of that value would let through. A match that has nothing in the model to merge is counted too.
- The recorded scores gain these counts and the found, missed and wrong pairs by difficulty, for every scored dataset; `docs/scores.md` shows them. A change fails the build.
- No AI service is involved.

**Out of scope**

- The AI service's suggestions (E24-S2) and choosing defaults (E24-S3).

## Files to create or change

- `src/onboardkit/evaluate/matches.py`, `evaluate/record.py`, `cli.py`, the recorded scores

## Acceptance criteria

- [ ] For each confidence the rules give a grouped match, the pairs, wrong pairs and unjudged pairs are counted.
- [ ] `score-matches` says what each merge threshold would let through and how much of it is wrong.
- [ ] Wrong matches are counted apart from missed ones, by difficulty.
- [ ] The counts are recorded for the scored datasets, and a changed count fails a test.

## Test plan

The score guard, and database tests on the sample dataset.
