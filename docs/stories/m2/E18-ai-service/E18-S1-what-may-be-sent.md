# E18-S1: Decide in one place what may be sent

| Epic | Size | Depends on |
|---|---|---|
| [E18: A safe way to ask the AI service](../../../epics/m2-mapping-and-matching-epics.md#e18-a-safe-way-to-ask-the-ai-service) | M | M1 |

## User story

As a firm's operations lead, I want one rule for what leaves the product, so that I can say what the AI service ever sees.

## Context

The [decision](../../../epics/m2-mapping-and-matching-epics.md#decisions): headers and a few sample values per column; for a match, the facts being compared; never tax id digits or account numbers. A column's meaning is unknown when it is sent for mapping, so the rule cannot depend on knowing which column holds an account number.

## Scope

- A request is built only through `assist/payload.py`; nothing else hands data to the client.
- Sample values keep their shape and lose their digits: every digit is sent as `9`.
- At most five distinct sample values per column, chosen the same way every time, each cut to a set length.
- For a match, numbers and dates are compared in code and only the outcome is sent (`date of birth: same`), never the values.
- `docs/ai-service.md` states the rule in plain words.

**Out of scope**

- Calling the service (E18-S2).

## Technical design

- Payloads are typed (`ColumnSamples`, `MatchEvidence`), not free dictionaries; the client accepts only these types.
- Masking all digits is stricter than the decision requires. It keeps the format (`99/99/9999`, `AA999999`), which is what a column's meaning shows itself by.
- Names, emails and street names in samples are sent as they are. The data is synthetic; `docs/ai-service.md` says so.

## Files to create or change

- `src/onboardkit/assist/__init__.py`, `payload.py`
- `docs/ai-service.md`
- `tests/assist/test_payload.py`

## Acceptance criteria

- [ ] No payload built from a generated `nightmare` dataset contains any account number or tax id digits of its answer key.
- [ ] A match payload contains no date and no amount.
- [ ] The same input gives the same payload.
- [ ] An import guard fails if the SDK is imported outside `assist/`.

## Test plan

Unit tests of masking and sampling; a sweep over every column and value of a generated dataset.

## Risks and notes

- Masked amounts lose their size. If E24 shows money columns are confused, revisit with E19.
