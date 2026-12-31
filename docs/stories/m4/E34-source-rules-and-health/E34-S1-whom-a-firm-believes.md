# E34-S1: Say whom the firm believes

| Epic | Size | Depends on |
|---|---|---|
| [E34: Source rules and health](../../../epics/m4-reconciliation-and-exceptions-epics.md#e34-source-rules-and-health) | S | E32 |

## User story

As a lead, I want to say which source my firm trusts, so that the exception list measures the others against it.

## Scope

- One order of `custodian`, `crm` and `book_of_business` per firm. The default is that order.
- `reconcile rules show` and `reconcile rules set --order ...`; `default` restores the default.
- A change is added to the record of decisions, with who made it, why and what it replaced.
- The rule changes what the exception list believes. It does not change the values the model and the reports hold.
- It covers the account figures that are compared (balance and type). Comparing people data is not built.
- Severity of a missing account still follows which source lacks it.

## Acceptance criteria

- [ ] The order can be shown and changed, and an order that does not name each source once is refused.
- [ ] After a change, the list takes the first source's value as the believed one.
- [ ] The change is recorded and survives building the model again.

## Test plan

Unit tests of the order and the comparison; a database test of a change and a rebuild.
