# What is sent to the AI service

onboardkit asks the Claude API for two things: what the columns of an unfamiliar file mean, and whether two records are the same person or household. This page is the rule for what goes into those requests.

All data in this project is synthetic. The rule is written as a real firm would need it.

## For a column

- Its header and its position.
- At most five sample values, each cut to 80 characters.
- **Every digit in a sample is sent as `9`.** `MC143753` is sent as `MC999999`, and `12/31/2025` as `99/99/9999`. The shape shows what a column is; the value is not needed.
- A header keeps short numbers (`Owner 1`). Runs of four or more digits are masked, in case a data row is mistaken for the header.

## For a possible match

- Names, household names, email, street, city and state, as each record states them, with digits masked.
- For date of birth, phone, tax id, postal code, account and household: only whether they are `same`, `different` or `missing`. The values are compared in code and never sent.

## Never sent

Tax id digits, account numbers, dates and amounts. Also file names, sheet names and whole rows.

## What this does not hide

Names, email addresses and street names in words are sent as they are, including any that stand in a notes column. A firm with real clients would have to accept that, or ask for a stricter rule.

## How it is enforced

Requests are built only from the types in [`assist/payload.py`](../src/onboardkit/assist/payload.py), which refuse an unmasked digit. No other package may import the service's SDK, and a test checks it.

## Asking the service

There is one way to it, [`assist/client.py`](../src/onboardkit/assist/client.py). Each question gets an answer of a stated shape, checked before it is used, or one plain reason why not: no credential, no connection, rate limit, refusal, cut off, or an answer of the wrong shape.

- **Credential.** The SDK finds it: `ant auth login` (a Claude Console account, separate from claude.ai) or `ANTHROPIC_API_KEY`. onboardkit never reads, prints or stores one.
- **Model.** `claude-opus-5-6`, or `ONBOARDKIT_AI_MODEL`. Effort is `medium`. A request declined for policy reasons is retried on another model by the API.
- **Retention.** The default model requires 30-day data retention, so an organization with zero data retention must set another model.
- **Check.** `onboardkit ai check` asks one tiny question, which is billed, and says whether the service can be used.

## When it is asked, and what is kept

`ONBOARDKIT_AI` says what a step does:

| Value | What happens |
|---|---|
| `off` (default) | Nothing is asked. The step reports that no suggestion was made. |
| `live` | The service is asked, which is billed. |
| `record` | As `live`, and the exchange is also written to the recordings folder. |
| `replay` | Only recordings answer. A request never recorded fails; the service is not asked. |

Every exchange of a firm (`live`, `record` or `replay`) is stored in the database with what was sent, the answer or the reason there is none, the model, the time and the tokens. A recording is named by the hash of the model, instructions, answer shape and payload, so a changed prompt has no recording. The folder is `tests/assist/recordings`, or `ONBOARDKIT_AI_RECORDINGS`.

To measure how often suggestions are right, run `python scripts/record_ai_answers.py` from the repository root with `ONBOARDKIT_AI=record`. It is billed: 10 requests about columns and up to 40 about pairs, on synthetic data. Commit the recordings and `tests/evaluate/expected/suggestions.json` it writes; tests replay them from then on.

`onboardkit ai check` alone asks the service directly, whatever the value. With `--firm NAME` it asks the way a step does.

## Which steps ask

- **Column mapping** (`onboardkit mapping suggest`, E19): one request for each unmatched file, holding its headers and masked samples. The answer is stored as a proposal for a person to approve.
- **Uncertain matches** (`onboardkit judge`, E21): one request for each uncertain pair, up to a limit. The answer is kept as a note beside the candidate and changes no verdict.
