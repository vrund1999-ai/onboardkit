# E33-S1: See the most severe exceptions first

| Epic | Size | Depends on |
|---|---|---|
| [E33: Working the exceptions](../../../epics/m4-reconciliation-and-exceptions-epics.md#e33-working-the-exceptions) | S | E32 |

## User story

As a reviewer, I want the problems that matter most at the top.

## Scope

- High: an account the custodian lacks; a balance $10,000 or 2 percent out.
- Medium: an account the CRM lacks; a different type; a smaller balance gap.
- Low: an account the book lacks; a balance within tolerance.
- Within a severity the larger balance gap comes first.

## Acceptance criteria

- [ ] Each exception shows its severity, and the list is ordered by it.

## Test plan

Unit tests of the rules; a database test of the order.
