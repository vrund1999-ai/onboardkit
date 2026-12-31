# E34-S2: See how well the sources agree

| Epic | Size | Depends on |
|---|---|---|
| [E34: Source rules and health](../../../epics/m4-reconciliation-and-exceptions-epics.md#e34-source-rules-and-health) | M | E34-S1 |

## User story

As a lead, I want one view of how well the sources agree, so that I can tell whether it is getting better.

## Scope

- `reconcile health` shows, for each submission the model was built from, how many accounts have no material exception, and per source the accounts it lacks, the figures it states differently and those within rounding.
- Each build of the model keeps these figures for its submission; building it again replaces them. Changing the order of belief replaces those of the current model only, and each line says which order it was measured with.
- Submissions built before this have no figures until they are built again.
- Exceptions that were accepted or marked fixed still count: the figures describe the data, not the work list.

## Acceptance criteria

- [ ] The view shows the current figures, per source.
- [ ] Earlier submissions stay listed, so two can be compared.

## Test plan

Unit test of the counting; a database test of measuring and replacing.
