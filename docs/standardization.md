# Standardization rules

How text from the sources becomes clean values. The code is in `src/onboardkit/standardize/`. Every converter returns a value, or nothing when the text cannot be read, and flags for a person to look at. Nothing is guessed silently, and empty text is not a problem. All data is synthetic.

## Dates

All three sources are American.

| Written | Read as | Flag |
|---|---|---|
| `2025-03-30`, `20251231`, `30 Mar 2025`, `March 30, 2025` | As written | |
| `03/30/2025` | Month first; day first when only that is possible | `day_first` when read day first |
| `30.03.2025` | Day first | |
| Either of the two above with both numbers 12 or less and different, such as `03/04/1980` | By the rule for its punctuation: 4 March 1980 with slashes | `ambiguous_date` |
| Two-digit year, `07/29/21` | 20yy unless that is after the report date, then 19yy | `two_digit_year` when 19yy would be 105 years old or less |
| Anything else, or an impossible date | Nothing | `unreadable` |

The report date comes from the caller, never from the clock.

## Amounts and quantities

`$`, thousands commas and spaces are removed; `k` means thousands; parentheses or a leading minus mean negative. A leading `~` is removed and flagged `approximate`. Money keeps two places and quantities six, rounding half even, flagged `rounded` when digits were lost.

## Identifiers

Account numbers lose spaces and hyphens and are upper-cased. Missing leading zeros are restored (flag `padded`) only when the custodian's numbers in the same submission share one prefix; the longest of them gives the width. Contact and household ids are trimmed and upper-cased.

## Categories

The accepted spellings are listed in [`categories.yaml`](../src/onboardkit/standardize/categories.yaml). Anything else gives nothing, flagged `unknown_category`. The book of business's `IRA` does not say which kind, so it is `ira`, flagged `imprecise`.

## Names

Extra spaces and a stray trailing full stop are removed. Case is changed only when a whole value is upper or lower case; a re-cased `Mc` name is flagged `recased`. Owner names are read as `LAST, FIRST M SUFFIX`; without a comma as `FIRST M LAST SUFFIX`, flagged `order_assumed`. Nicknames, initials, typos and swapped names are left alone: they are for matching (M2).

## Phones, states, postal codes, addresses

| Kind | Clean form | Otherwise |
|---|---|---|
| Phone | `(743) 555-0120` | `unreadable` |
| State, including territories | Two-letter code | `unreadable` |
| Postal code | `12345` or `12345-6789` | `unreadable` |
| One-line address | Street, city, state and postal code from `street, city, ST 12345` | `unsplit`, and the line stays whole |

## Standardizing a submission

Runs for one firm take turns, because each replaces the firm's model; runs for different firms do not wait.

`onboardkit standardize <submission> --firm NAME` converts every data row of the recognized files. Which converter a column uses is listed in [`columns.yaml`](../src/onboardkit/standardize/columns.yaml); other columns get no result. The original row is never changed. Each result records the clean value, whether it differs from the original, and its flags; running again gives the same result.

A file's own report date settles its two-digit years. A file without one uses `--as-of`, or else the latest report date in the submission. `--show-flags` lists every flagged value. The exit code is `3` when some file could not be standardized; flags alone do not change it.
