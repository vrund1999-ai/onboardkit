# M5: Client-ready reporting — Epics

This document breaks the M5 milestone from the [roadmap](../../ROADMAP.md) into epics. Like the roadmap, it describes business capabilities and outcomes, not implementation. Stories, with technical detail, are written per epic when work on it is about to start.

All data is synthetic. No real client or firm data is used anywhere.

Epic numbering continues from [M4](m4-reconciliation-and-exceptions-epics.md) (E32 to E35).

## Milestone goal

Deliver output an advisor can open, understand, and act on immediately.

## What M3 and M4 give us

One reviewed model of the firm, every value traced to its cell, and a worked list of where the sources disagree. What is missing: nothing an advisor can be handed. The only outputs are command-line text and the review screen.

## Epic overview

| # | Epic | Why it matters | Depends on |
|---|---|---|---|
| E36 | The household summary workbook | The thing the advisor actually opens | E13, E34 |
| E37 | What a first client conversation needs | A report must say how far it can be relied on | E36, E33 |
| E38 | The exceptions view | The firm's own people need the whole list | E36, E33 |
| E39 | What changed | A firm will not trust figures it cannot connect to its own files | E36, E25 |
| E40 | Presentation and the firm's own words | It is handed to clients under the firm's name | E36 |

---

## E36: The household summary workbook

**Goal:** Each household's members, accounts and balances, in one clear layout.

**Capabilities**
- One workbook for a firm, with an overview and a sheet for each household.
- The balance shown is the one the firm believes, and says which source and date it is from.
- Totals add up, and can be checked against the accounts listed.
- The same inputs and decisions give the same file.

**Done when**
- The sample firm's workbook opens with every household, and its totals match the model.

---

## E37: What a first client conversation needs

**Goal:** A summary that is honest about its own state.

**Capabilities**
- A banner says whether anything still waits for review, and how much.
- High-severity exceptions that touch a household appear with that household.

**Done when**
- A summary with pending items cannot be mistaken for a final one.

---

## E38: The exceptions view

**Goal:** Every open disagreement, for internal use.

**Capabilities**
- All open exceptions with severity, both values, where they are written, and what was done.
- Kept apart from what a client sees.

**Done when**
- The view holds what `reconcile show` lists.

---

## E39: What changed

**Goal:** Explain the difference between the files as sent and the result.

**Capabilities**
- Values that were cleaned, records that were merged and decisions that were made, each with its reason.

**Done when**
- A figure in the summary can be followed back to the firm's own file.

---

## E40: Presentation and the firm's own words

**Goal:** Polished enough to hand to a client without rework.

**Capabilities**
- Consistent formatting, naming and page layout.
- A firm sets its name, labels and terms.

**Done when**
- Two firms get reports in their own words from the same code.
