# E24-S2: Score the AI service's suggestions

| Epic | Size | Depends on |
|---|---|---|
| [E24: Measuring suggestion quality](../../../epics/m2-mapping-and-matching-epics.md#e24-measuring-suggestion-quality) | M | E19-S2, E21-S1, E24-S1 |

## User story

As a person relying on suggestions, I want to know how often they are right, at each confidence.

## Scope

- Mapping suggestions are scored against the column key, and suggestions on uncertain pairs against the match key by difficulty, both by confidence.
- The scores are computed from recorded answers, recorded with the others and guarded.

**Out of scope**

- Tuning prompts per firm.

## What it needs

Recorded answers. Recording calls the service, is billed and needs a person's own credential; tests and CI only replay.

## Acceptance criteria

- [ ] Column suggestions are counted right and wrong at each confidence.
- [ ] Pair suggestions are counted right, wrong and unsure at each confidence, by difficulty.
- [ ] The scores come from recordings, and a changed count fails a test.

## Test plan

Scoring tested with a stand-in service; the recorded scores from recordings.
