# E12-S1: Dates and amounts

| Epic | Size | Depends on |
|---|---|---|
| [E12: Standardized values](../../../epics/m1-ingestion-epics.md#e12-standardized-values) | M | E11 |

## User story

As an onboarding analyst, I want every date and amount in one form, with the doubtful ones pointed out, so that I can trust them without reading each file.

## Context

The generator writes dates as `2025-03-30`, `03/30/2025`, `30 Mar 2025`, `March 30, 2025`, `30.03.2025`, `03/30/25`, `20251231`, and, as a deliberate mistake, day first with slashes. Amounts appear as `1,234.50`, `$1,234.50`, `$1,235`, `$205.2k`, `~1234` and plain numbers. The [M1 decision](../../../epics/m1-ingestion-epics.md#decisions) is: each source has a documented date rule, and a value that could be read two ways is also flagged.

## Scope

- Pure functions that turn text into a `date`, or into a `Decimal` amount or quantity, and return any flags.
- A short rule table per source, in `docs/standardization.md`.

**Out of scope:** reading the database, deciding what a column means.

## Technical design

`onboardkit.standardize.dates` and `.amounts`. Each returns `Result(value, flags)`; `value` is `None` when the text cannot be read. No function reads the clock: the reference date is an argument.

| Form | Reading | Flag |
|---|---|---|
| ISO, `YYYYMMDD`, month written as a word | As written | none |
| `a/b/YYYY` | Month first (all three sources are American). If only day first is possible, day first | `ambiguous_date` when both parts are 12 or less and differ; `day_first` when read day first |
| `a.b.YYYY` | Day first (the usual meaning of dots) | `ambiguous_date` under the same condition |
| Two-digit year | 20yy if not after the reference date, otherwise 19yy | `two_digit_year` when the 19yy reading would also give an age of 105 or less |
| Anything else, or an impossible date | No value | `unreadable` |

Amounts: remove `$`, thousands commas and surrounding space; `k` multiplies by 1000; parentheses or a leading minus is negative; a leading `~` is removed and flagged `approximate`. Money is rounded to cents (half even) and flagged `rounded` if digits were lost. Quantities keep six places.

The reference date is the file's report date (custodian preamble, book `Updated:` line), otherwise a date given on the command line, otherwise the latest report date in the submission.

## Files to create or change

`src/onboardkit/standardize/{__init__,result,dates,amounts}.py`, `tests/standardize/`, `docs/standardization.md`.

## Acceptance criteria

- [ ] Every date and money variant the `formats` mess type can produce converts to the true value, or carries a flag.
- [ ] A day-month swapped date is always flagged.
- [ ] `03/04/1980` gives 4 March 1980 with `ambiguous_date`.
- [ ] Text that is not a date or amount gives no value and `unreadable`, never a guess.
- [ ] The same input and reference date always give the same result.

## Test plan

Table-driven tests, plus a test that runs the generator's own variant functions over many values and compares with the originals.

## Risks and notes

**Many ambiguous flags are expected.** In the `nightmare` demo data, 180 of 496 slash dates in the custodian's open-date column can be read both ways, most of them in the custodian's normal format. Following the decision literally flags them all. A quieter alternative is to skip the flag when the rest of the column shows one order and the value matches it, at the cost of hiding a real swap.
