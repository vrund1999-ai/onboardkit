# Scores against the answer key

How well onboardkit reads the synthetic datasets, whose right answers are known. Generator version 0.4.0, seed 42.

`scripts/update_expected_scores.py` writes this page. Do not edit it by hand: a test compares it with the recorded scores, and another compares those with what the code does.

`clean`, `typical` and `nightmare` are the sample-size datasets of those mess levels; `demo` is the `typical` dataset at default size.

## Is everything there, and traceable?

| Dataset | Rows | Rows lost | Facts cited to the wrong row | Facts citing no row |
| --- | ---: | ---: | ---: | ---: |
| clean | 498 | 0 | 0 | 0 |
| typical | 482 | 0 | 0 | 0 |
| nightmare | 461 | 0 | 0 | 0 |
| demo | 8,533 | 0 | 0 | 0 |

## Were the values read correctly?

| Dataset | Values | Correct | Flagged | Source differs | Wrong |
| --- | ---: | ---: | ---: | ---: | ---: |
| clean | 3,544 | 3,544 | 0 | 0 | 0 |
| typical | 3,470 | 3,413 | 4 | 53 | 0 |
| nightmare | 3,362 | 3,302 | 5 | 55 | 0 |
| demo | 62,196 | 61,334 | 41 | 821 | 0 |

- **Correct:** says what is true.
- **Flagged:** differs, and onboardkit said a person should look.
- **Source differs:** read faithfully from a source that says something else, such as a typo or a stale balance.
- **Wrong:** onboardkit's own mistake.

## Did matching find the right pairs?

Pairs of rows about one person or household, matched by rules alone.

| Dataset | Kind | Expected | Found | Missed | Wrong |
| --- | --- | ---: | ---: | ---: | ---: |
| clean | person | 663 | 663 | 0 | 0 |
| clean | household | 142 | 142 | 0 | 0 |
| typical | person | 547 | 445 | 102 | 0 |
| typical | household | 106 | 105 | 1 | 0 |
| nightmare | person | 372 | 320 | 52 | 0 |
| nightmare | household | 81 | 63 | 18 | 0 |
| demo | person | 8,521 | 7,545 | 976 | 0 |
| demo | household | 1,734 | 1,706 | 28 | 0 |

## What would a merge threshold let through?

The person matches at or above each value, which a firm's merge threshold would no longer ask about. Not every one changes the model: an adult named on a household line, say, has nothing there to merge.

| Dataset | Threshold | Matches | Wrong | Cannot be judged |
| --- | ---: | ---: | ---: | ---: |
| clean | 0.98 | 168 | 0 | 0 |
| clean | 0.95 | 185 | 0 | 0 |
| clean | 0.90 | 284 | 0 | 0 |
| typical | 0.98 | 98 | 0 | 0 |
| typical | 0.95 | 119 | 0 | 0 |
| typical | 0.90 | 189 | 0 | 0 |
| typical | 0.85 | 196 | 0 | 0 |
| nightmare | 0.98 | 67 | 0 | 0 |
| nightmare | 0.95 | 84 | 0 | 0 |
| nightmare | 0.90 | 113 | 0 | 0 |
| nightmare | 0.85 | 131 | 0 | 0 |
| demo | 0.98 | 1,873 | 0 | 6 |
| demo | 0.95 | 2,119 | 0 | 6 |
| demo | 0.90 | 2,925 | 0 | 15 |
| demo | 0.85 | 3,045 | 0 | 15 |

`onboardkit score` shows the same for one submission, column by column; see [getting started](getting-started.md).
