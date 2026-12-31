# E32-S3: Measure what is found against the known discrepancies

| Epic | Size | Depends on |
|---|---|---|
| [E32: Finding disagreements](../../../epics/m4-reconciliation-and-exceptions-epics.md#e32-finding-disagreements) | S | E32-S1, E32-S2 |

## User story

As a developer, I want to know what reconciliation misses and what it invents.

## Scope

- `onboardkit score-exceptions <dataset> --firm`, in the evaluation package, which alone reads answer keys.
- For missing accounts, balances and types: how many of the key's are found, which are missed, and what is reported that the key does not hold.
- Entries about anything else are counted as not looked for.

## Acceptance criteria

- [ ] The counts, each missed entry and each extra one are printed.
- [ ] A dataset that is not what the firm submitted is refused.

## Test plan

A database test on the sample dataset.
