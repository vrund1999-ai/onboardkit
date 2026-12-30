# E18-S3: Keep every exchange and replay it

| Epic | Size | Depends on |
|---|---|---|
| [E18: A safe way to ask the AI service](../../../epics/m2-mapping-and-matching-epics.md#e18-a-safe-way-to-ask-the-ai-service) | M | E18-S2 |

## User story

As a reviewer, I want to see what was asked and answered, and as a developer I want tests that need no service.

## Context

The [decision](../../../epics/m2-mapping-and-matching-epics.md#decisions): tests and CI never call the service; live calls happen only when a person asks, with their own key.

## Scope

- A mode, `off` (default), `live`, `record` or `replay`, set by `ONBOARDKIT_AI`.
- In `record`, each request and answer is written to a recordings folder; in `replay`, only recordings answer.
- Every exchange of a firm is stored in the database with its model, time and outcome.
- When the service is off or unavailable, the caller gets one "no suggestion" result and manual work carries on.

**Out of scope**

- A screen for past exchanges (M3).

## Technical design

- A recording's key is the SHA-256 of the canonical request (model, instructions, schema, payload). A changed prompt has no recording, so replay fails loudly and names the request.
- `onboardkit ai check --firm NAME` asks the check question the way a step does. It is the command that shows a step finishing without a suggestion until E19 and E21 add theirs.
- Recordings are small JSON files under `tests/assist/recordings/`, holding only what `payload.py` allows and no headers.
- Table `ai_exchange` (firm scoped): request, answer or error, model, request id, tokens, time. New migration.
- The test suite forces `replay` and fails on any attempt to open a live client.

## Files to create or change

- `src/onboardkit/assist/record.py`, `client.py`
- `src/onboardkit/model/tables.py`, a migration
- `tests/conftest.py`, `tests/assist/`
- `docs/ai-service.md`, `docs/testing.md`

## Acceptance criteria

- [ ] `record` then `replay` returns the same answer with the network disabled.
- [ ] A request without a recording fails in `replay`; it never falls back to a live call.
- [ ] With `off` or no credentials, a command says no suggestion was made and finishes.
- [ ] Every stored exchange belongs to one firm.
- [ ] CI passes with no credential configured.

## Test plan

Replay tests with hand-made recordings; database tests for the table.

## Risks and notes

- Recordings go stale when a prompt changes, and re-recording costs money. Keep the set small.
