# E29-S2: Decide on matches through the API

| Epic | Size | Depends on |
|---|---|---|
| [E29: The backend API](../../../epics/m3-review-and-audit-epics.md#e29-the-backend-api) | M | E29-S1, E27 |

## User story

As a developer of the review screen, I want every match decision of the command line available through the API.

## Scope

- Approve and reject, by number and by hand; undo; decide one pattern at once; split; confirm a disagreement; apply to the model.
- Every decision names the reviewer; the API never guesses one.

## Acceptance criteria

- [ ] Each of these works through the API and is on the record under the reviewer named.
- [ ] A decision without a reviewer is refused, and nothing changes.
- [ ] A bulk decision shows what it would do unless told to go ahead.

## Test plan

Database tests through the application's test client.
