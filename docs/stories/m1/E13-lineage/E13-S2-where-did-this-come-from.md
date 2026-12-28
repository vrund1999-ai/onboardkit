# E13-S2: Ask where a value came from

| Epic | Size | Depends on |
|---|---|---|
| [E13: Lineage](../../../epics/m1-ingestion-epics.md#e13-lineage) | M | E13-S1 |

## User story

As an onboarding analyst, I want to ask where an account's or a client's values came from, so that I can answer a question about one of them.

## Context

The origins exist but only SQL can read them.

## Scope

- `onboardkit trace value account|client|household|security KEY --firm NAME`.

**Out of scope:** searching by name; editing values.

## Technical design

The key is what a source calls the thing: an account number, contact id, household id or symbol, looked up through `alias`, in any of its written forms. For an account the output includes its balances and holdings. Each line shows the fact, the clean value, the original text, and file, sheet, row and column. A fact taken from one source although another also states it says so. For that the build keeps the other source's cell too, as an origin marked not chosen (`value_origin.chosen`, migration). An unknown key exits `1`. The logic is a function in a package; the command only prints.

## Files to create or change

`src/onboardkit/lineage/`, `cli.py`, `model/tables.py`, a migration, `standardize/build.py`, tests, `docs/getting-started.md`, `docs/architecture.md`.

## Acceptance criteria

- [ ] Every fact of the asked entity is listed with its cell.
- [ ] The same account is found by any source's spelling of its number.
- [ ] An unknown key says so and exits `1`.
- [ ] Another firm's key is not found.

## Test plan

Database tests on the demo exports, including two firms holding the same account number.

## Risks and notes

An account with many holdings prints a long list; `--fact` narrows it.
