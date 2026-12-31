# E33-S2: Resolve exceptions and keep the record

| Epic | Size | Depends on |
|---|---|---|
| [E33: Working the exceptions](../../../epics/m4-reconciliation-and-exceptions-epics.md#e33-working-the-exceptions) | M | E33-S1, E25 |

## User story

As a reviewer, I want to assign, explain and close exceptions, and not do it again after a re-run.

## Scope

- An exception is named `account:field:source`, for example `MC143753:balance:book_of_business`, so what was recorded is found again after the model is rebuilt.
- `reconcile assign`, `note`, `accept`, `fixed`, `reopen` and `history`; each needs `--by`.
- Accepting holds while the two values stay the same. Marking fixed holds for the submission it was marked in; a later one that still shows it reopens it.
- `reconcile show` lists what is open; `--all` adds what is closed.
- Entries go to their own table, which the database refuses to change or delete.

## Acceptance criteria

- [ ] An exception can be assigned, explained, accepted or marked fixed, and its history is listed.
- [ ] Building the model again keeps what was recorded.
- [ ] A closed exception whose values changed, or that a later submission still shows after being marked fixed, is open again and says so.
- [ ] Nothing recorded can be changed or removed.

## Test plan

Unit tests of when a closure holds; a database test through a rebuild.
