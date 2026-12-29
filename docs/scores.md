# Scores against the answer key

How well onboardkit reads the synthetic datasets, whose right answers are known. Generator version 0.3.0, seed 42.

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

`onboardkit score` shows the same for one submission, column by column; see [getting started](getting-started.md).
