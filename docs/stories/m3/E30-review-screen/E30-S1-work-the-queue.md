# E30-S1: Work the queue on screens

| Epic | Size | Depends on |
|---|---|---|
| [E30: The review screen](../../../epics/m3-review-and-audit-epics.md#e30-the-review-screen) | M | E29 |

## User story

As a reviewer who does not use a command line, I want to work a firm's queue on screens.

## Scope

- `onboardkit screen` starts the API and a Streamlit screen together, on this machine only, with Streamlit's usage reporting off.
- The queue, most money first, with both records side by side, their source rows and the evidence; approve or reject.
- What was decided, with taking one back and splitting a record off; pairs decided by pattern; disagreements to confirm; putting decisions into the model.
- The reviewer's name is needed before anything can be decided. Text from a firm's files is never read as formatting.

## Acceptance criteria

- [ ] A demo firm's person pairs can be worked from the screen alone.
- [ ] Each decision is on the record under the name given.
- [ ] Without a name nothing can be decided.

## Test plan

Streamlit's application test against the running API on the sample dataset, and screenshots.
