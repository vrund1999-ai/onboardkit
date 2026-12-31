# E29-S1: Read the queue, evidence and record through the API

| Epic | Size | Depends on |
|---|---|---|
| [E29: The backend API](../../../epics/m3-review-and-audit-epics.md#e29-the-backend-api) | M | E26, E28 |

## User story

As a developer of the review screen, I want to read everything a reviewer can see through one API.

## Scope

- `onboardkit serve` runs a FastAPI application on this machine only (`127.0.0.1`). It refuses to start on a database that is not up to date.
- Read routes under `/firms/{firm}` for the queue, the pairs, one pair's evidence, the patterns, the disagreements, the decisions and the history; and the list of firms.
- They call the same code as the command line.
- A refusal is a 400 with the command line's message. Requests naming another host are refused.

## Acceptance criteria

- [ ] Each thing above can be read, and says what the command line says.
- [ ] One firm's address never returns another firm's data.
- [ ] An unknown firm or number is refused with a message.

## Test plan

Database tests through the application's test client.
