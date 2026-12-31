# M4: Reconciliation and exceptions — Epics

This document breaks the M4 milestone from the [roadmap](../../ROADMAP.md) into epics. Like the roadmap, it describes business capabilities and outcomes, not implementation. Stories, with technical detail, are written per epic when work on it is about to start.

All data is synthetic. No real client or firm data is used anywhere.

Epic numbering continues from [M3](m3-review-and-audit-epics.md) (E25 to E31).

## Milestone goal

Surface where the sources disagree so problems are found before the client does.

## What M2 and M3 give us

One model of the firm, with every stored fact traced to the cell it came from, including what other sources said and was not chosen. What is missing: nothing lists where the sources disagree.

## Epic overview

| # | Epic | Why it matters | Depends on |
|---|---|---|---|
| E32 | Finding disagreements | A problem nobody has seen cannot be fixed | E13 |
| E33 | Working the exceptions | A list is only useful if it shrinks and stays shrunk | E32, E25 |
| E34 | Source rules and health | Firms differ in whom they trust, and a lead needs one view | E32 |
| E35 | The rest of the comparisons | Status, ownership and registration differ too | E32 |

---

## E32: Finding disagreements

**Goal:** Know which accounts a source lacks and which figures differ.

**Capabilities**
- Accounts one delivered source has and another lacks are listed.
- Balances and account types stated differently are listed, with both values and where they are written.
- Rounding is told apart from a real difference.
- What is found is measured against the known discrepancies of the synthetic data.

**Done when**
- The sample dataset's list can be checked against its answer key.

---

## E33: Working the exceptions

**Goal:** Each exception is classified, ordered by what matters, and resolved with a record.

**Capabilities**
- Each exception has a severity, and the list is ordered by it.
- An exception can be assigned, explained, accepted or marked fixed, with history kept.
- Building the model again keeps what was decided, and reopens what has changed since.

**Done when**
- A person can work the list to empty and it stays that way until the data changes.

---

## E34: Source rules and health

**Goal:** A firm says whom to believe, and sees how well its sources agree.

**Capabilities**
- The default order of belief can be changed per firm.
- One view shows how well the sources agree, now and over earlier submissions.

**Done when**
- Changing a rule changes what the list believes, and the change is recorded.

---

## E35: The rest of the comparisons

**Goal:** Nothing the roadmap names is left uncompared.

**Capabilities**
- Status, ownership and registration are compared.
- Closed accounts on a book's archive sheet are not mistaken for missing ones, and real gaps among them are found.

**Done when**
- The answer key holds no kind of discrepancy that is not looked for.
