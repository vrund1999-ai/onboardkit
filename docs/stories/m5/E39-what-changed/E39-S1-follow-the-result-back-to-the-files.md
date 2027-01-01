# E39-S1: Follow the result back to the files

| Epic | Size | Depends on |
|---|---|---|
| [E39: What changed](../../../epics/m5-client-ready-reporting-epics.md#e39-what-changed) | M | E36, E25 |

## User story

As the firm, I want to see how the result differs from the files I sent, so that I can trust its figures.

## Scope

- `onboardkit workbook changes --firm ... --out file.xlsx`, a file apart from the household summary.
- `Figures`: every account of the summary with the file, sheet, row and column its balance was read from, and whether it counts in the totals.
- `Cleaned values`: each cell the result says differently from the file, as sent and as used, with what was done.
- `Combined records`: the rows that make up each account and person built from more than one, with why.
- `Decisions`: the decision log: when, who, what, what it replaced and why.
- Every sheet shows the review status. The same data gives the same file.
- The file holds personal details from the firm's files, as they were sent.

## Out of scope

- Households built from several rows.

## Acceptance criteria

- [ ] Each balance is in the cell the file names for it, and the counted ones add up to the summary total.
- [ ] Each cleaned value gives what was done to it.
- [ ] Combined records and decisions give their reason where one was recorded.

## Test plan

A database test on the sample dataset that opens the exported files and reads the named cells.
