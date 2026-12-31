# E38-S1: Every exception, for internal use

| Epic | Size | Depends on |
|---|---|---|
| [E38: The exceptions view](../../../epics/m5-client-ready-reporting-epics.md#e38-the-exceptions-view) | M | E36, E33 |

## User story

As a lead, I want every open disagreement in one file, so that the team can work through them.

## Scope

- `onboardkit workbook exceptions --firm ... --out file.xlsx`, a file apart from the household summary.
- An `Open` sheet with everything `reconcile show` lists, in the same order: severity, name, household, what disagrees, both values, the cell, status, who has it and the note.
- A `Closed` sheet with what was accepted or marked fixed.
- Every sheet and printed page says it is internal, and shows the review status.
- The same data gives the same file.

## Acceptance criteria

- [ ] The open sheet holds what `reconcile show` lists.
- [ ] A closed exception moves to the closed sheet.
- [ ] Every sheet says it is not for clients.

## Test plan

A database test on the sample dataset, reading the file back.
