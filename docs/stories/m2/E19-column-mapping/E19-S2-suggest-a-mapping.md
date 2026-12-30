# E19-S2: Suggest a mapping with the AI service

| Epic | Size | Depends on |
|---|---|---|
| [E19: Column mapping suggestions](../../../epics/m2-mapping-and-matching-epics.md#e19-column-mapping-suggestions) | M | E18, E19-S1 |

## User story

As an operations person, I want each column of an unfamiliar file to come with a suggested meaning, so that I only check it.

## Scope

- `onboardkit mapping suggest <submission> --firm NAME` asks for each unmapped file and stores the answer as a proposal.
- For each column: the suggested column or nothing, a confidence and a short reason. `mapping show --file` prints them beside the values.
- A person approves it as in E19-S1. Nothing is applied by itself.

**Out of scope**

- Measuring how good the suggestions are (E24).
- Reusing confirmed mappings (E23).

## Technical design

- What is sent is a `ColumnsPayload` (E18-S1): headers and masked samples. The columns that may be chosen are fixed wording in the instructions.
- The request goes through `assist.record.suggest`, so it is off unless chosen, and every exchange is kept.
- An answer naming a column that does not exist, or the same one twice, is not proposed for that column.

## Files to create or change

- `src/onboardkit/mapping/suggest.py`, `cli.py`
- `tests/mapping/test_suggest.py`

## Acceptance criteria

- [ ] With a stand-in for the service, each unmapped file gets a proposal with a confidence and a reason for every column, and nothing is applied.
- [ ] With the service off or away, the command says so, finishes, and mapping by hand works.
- [ ] No account number, tax id or other digit of the file is in what is sent.
- [ ] A live suggestion for the `unfamiliar` sample succeeds (run by hand; in the pull request's evidence).

## Test plan

Database tests with a fake client.
