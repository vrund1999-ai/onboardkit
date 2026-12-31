# E31-S2: From a value to the decisions that shaped it

| Epic | Size | Depends on |
|---|---|---|
| [E31: Progress and tracing](../../../epics/m3-review-and-audit-epics.md#e31-progress-and-tracing) | S | E13-S2, E25, E29-S1 |

## User story

As a lead, I want to know not only which rows a value came from but what people decided about them.

## Scope

- `trace value` also lists the recorded decisions about the rows it cites: match decisions naming one of those rows, and mapping decisions about one of those files, for the submission in the model.
- The same over the API.

## Acceptance criteria

- [ ] A client combined by an approval shows that approval, with who and why.
- [ ] A value from a mapped file shows the mapping's approval.
- [ ] Decisions about other rows are not shown.

## Test plan

Database tests on the sample dataset.
