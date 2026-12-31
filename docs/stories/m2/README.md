# M2 Stories

Implementation-ready stories for the epics in [M2: AI-assisted mapping and entity matching](../../epics/m2-mapping-and-matching-epics.md). Each story is its own file and carries the technical detail needed to build it.

Stories are written per epic when work on it is about to start. Written so far: E17, E18 and E20, the three epics that can start together, then E19, E21, E22, E23 and E24.

## Story index

| Story | Title | Size | Depends on |
|---|---|---|---|
| **E17: Unfamiliar files in the test data** | | | |
| [E17-S1](E17-unfamiliar-files/E17-S1-renamed-and-reordered-columns.md) | Renamed and reordered columns | M | M1 |
| [E17-S2](E17-unfamiliar-files/E17-S2-columns-that-mean-nothing.md) | Columns that mean nothing to the model | S | E17-S1 |
| [E17-S3](E17-unfamiliar-files/E17-S3-release-unfamiliar-datasets.md) | Generate unfamiliar datasets and release them | S | E17-S2 |
| **E18: A safe way to ask the AI service** | | | |
| [E18-S1](E18-ai-service/E18-S1-what-may-be-sent.md) | Decide in one place what may be sent | M | M1 |
| [E18-S2](E18-ai-service/E18-S2-ask-and-check-the-answer.md) | Ask the service and check the answer | M | E18-S1 |
| [E18-S3](E18-ai-service/E18-S3-record-and-replay.md) | Keep every exchange and replay it | M | E18-S2 |
| **E19: Column mapping suggestions** | | | |
| [E19-S1](E19-column-mapping/E19-S1-map-a-file-by-hand.md) | Map a file by hand, approve it and load it | L | E17 |
| [E19-S2](E19-column-mapping/E19-S2-suggest-a-mapping.md) | Suggest a mapping with the AI service | M | E18, E19-S1 |
| **E20: Matching by rules** | | | |
| [E20-S1](E20-matching-by-rules/E20-S1-what-each-source-says.md) | Gather what each source says about each person and household | M | M1 |
| [E20-S2](E20-matching-by-rules/E20-S2-rules-and-evidence.md) | Match people and households by rules | L | E20-S1 |
| [E20-S3](E20-matching-by-rules/E20-S3-see-candidates-and-check-them.md) | See the candidates and check them against the key | M | E20-S2 |
| **E21: Judgment for uncertain matches** | | | |
| [E21-S1](E21-judgment/E21-S1-judge-uncertain-pairs.md) | Put uncertain pairs to the AI service | M | E18, E20 |
| **E22: Confidence, approval and applying** | | | |
| [E22-S1](E22-approval-and-applying/E22-S1-decide-on-matches.md) | Approve or reject a match | M | E20 |
| [E22-S2](E22-approval-and-applying/E22-S2-apply-approved-matches.md) | Apply approved matches to the model | L | E22-S1 |
| [E22-S3](E22-approval-and-applying/E22-S3-thresholds-per-firm.md) | Set what may be applied without asking | M | E22-S2, E19 |
| **E23: Remembering confirmed mappings** | | | |
| [E23-S1](E23-remembering-mappings/E23-S1-offer-a-confirmed-mapping-again.md) | Offer a confirmed mapping again | M | E19, E22-S3 |
| **E24: Measuring suggestion quality** | | | |
| [E24-S1](E24-suggestion-quality/E24-S1-score-the-rules-matches.md) | Score the rules' matches, and what a merge threshold would let through | M | E20-S3, E22-S3 |
| [E24-S2](E24-suggestion-quality/E24-S2-score-the-services-suggestions.md) | Score the AI service's suggestions | M | E19-S2, E21-S1, E24-S1 |
| [E24-S3](E24-suggestion-quality/E24-S3-choose-default-thresholds.md) | Choose the default thresholds | S | E24-S1, E24-S2 |

Sizes are relative: S is roughly half a day, M one to two days, L three days or more.

## Suggested build order

1. **Start together:** E17-S1, E18-S1 and E20-S1.
2. E17-S2 and E17-S3; E18-S2 and E18-S3; E20-S2.
3. E20-S3.
4. E19-S1, then E19-S2 and E21-S1.
5. E22-S1, E22-S2, E22-S3.
6. E23-S1.
7. E24-S1, E24-S2, E24-S3.

## Technical conventions

The [M1 conventions](../m1/README.md#technical-conventions-apply-to-every-m1-story) still apply. M2 adds:

- **Two new packages:** `assist/` (everything that talks to the AI service) and `matching/`. Only `assist/` imports the `anthropic` SDK.
- **What is sent** follows [the recorded decision](../../epics/m2-mapping-and-matching-epics.md#decisions) and is built in one place (E18-S1).
- **Tests and CI never call the service.** They replay recordings (E18-S3).
- **Nothing suggested changes the model by itself.** Applying is E22.
