# E37-S2: Show high-severity exceptions with their household

| Epic | Size | Depends on |
|---|---|---|
| [E37: What a first client conversation needs](../../../epics/m5-client-ready-reporting-epics.md#e37-what-a-first-client-conversation-needs) | M | E36-S1, E33 |

## User story

As an advisor, I want the serious disagreements beside the household they touch.

## Scope

- Open exceptions of high severity are listed on the sheet of the household holding the account, in words, and counted on the overview.
- Accepted or fixed ones are left out, as they are from the list to work.

## Acceptance criteria

- [ ] Every open high-severity exception appears once.
- [ ] Accepting one removes it.

## Test plan

Unit tests of the banner and wording; a database test on the sample dataset.
