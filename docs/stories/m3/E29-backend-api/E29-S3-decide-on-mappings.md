# E29-S3: Decide on mappings through the API

| Epic | Size | Depends on |
|---|---|---|
| [E29: The backend API](../../../epics/m3-review-and-audit-epics.md#e29-the-backend-api) | M | E29-S2 |

## User story

As a developer of the review screen, I want to review a file's mapping through the API.

## Scope

- Read a submission's mappings; set, approve, reject and withdraw one.
- A test fails when a review command of the command line has no route.

## Acceptance criteria

- [ ] An unfamiliar file can be mapped and approved through the API alone.
- [ ] Every command a reviewer uses has a route, and a test enforces it.

## Test plan

Database tests on an unfamiliar sample dataset.
