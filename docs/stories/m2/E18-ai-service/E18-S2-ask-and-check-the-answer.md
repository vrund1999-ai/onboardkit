# E18-S2: Ask the service and check the answer

| Epic | Size | Depends on |
|---|---|---|
| [E18: A safe way to ask the AI service](../../../epics/m2-mapping-and-matching-epics.md#e18-a-safe-way-to-ask-the-ai-service) | M | E18-S1 |

## User story

As a developer of the suggestion steps, I want one function that asks and returns a checked answer or a clear reason why not, so that no step handles the service itself.

## Context

This is the only live path to the Claude API. Check the current API documentation when building it; the settings below are what it said on 2026-12-29.

## Scope

- `ask(payload, answer_type)` in `assist/client.py`, using the official `anthropic` SDK.
- Default model `claude-opus-5-6`, overridden by `ONBOARDKIT_AI_MODEL`; effort set explicitly.
- The answer is constrained to a schema and validated before it is returned.
- Each way of not getting an answer is its own error with a plain message: no credentials, no connection, rate limit, refusal, cut off, answer not matching the schema.
- `onboardkit ai check` asks one tiny question and says whether the service can be used.

**Out of scope**

- Storing and replaying (E18-S3).
- Other providers.
- The prompts for mapping and matching (E19, E21).

## Technical design

- Structured output (`output_config.format`) with a Pydantic type. Use an answer only when `stop_reason` is `end_turn`; `refusal`, `max_tokens` and `schema_enforcement_failed` are errors, not answers.
- Server-side refusal fallbacks on (`fallbacks="default"` with its beta header), unless they cannot be combined with structured output in the SDK version used; then say so here.
- The SDK's own retries; no retry loop of our own.
- The client resolves credentials from the environment. The product never reads, prints or stores a key.
- `anthropic` becomes a dependency. This model needs 30-day data retention; `docs/ai-service.md` says so.

## Files to create or change

- `src/onboardkit/assist/client.py`, `errors.py`
- `src/onboardkit/cli.py`
- `pyproject.toml`, `uv.lock`
- `docs/ai-service.md`
- `tests/assist/test_client.py`

## Acceptance criteria

- [ ] With no credentials, `ai check` explains how to set them and exits non-zero without a traceback.
- [ ] Each failure above is shown by a test with a fake client.
- [ ] An answer that does not match the schema never reaches the caller.
- [ ] No key or token appears in any output or log.
- [ ] A live `ai check` with a real credential succeeds (run by hand; its output is PR evidence).

## Test plan

A fake client for every outcome; one manual live run.

## Risks and notes

- The live criterion needs a Claude API credential and costs a little. Without one the story cannot be marked done.
