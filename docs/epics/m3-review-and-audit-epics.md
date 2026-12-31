# M3: Human review and audit trail — Epics

This document breaks the M3 milestone from the [roadmap](../../ROADMAP.md) into epics. Like the roadmap, it describes business capabilities and outcomes, not implementation. Stories, with technical detail, are written per epic when work on it is about to start.

All data is synthetic. No real client or firm data is used anywhere.

Epic numbering continues from [M2](m2-mapping-and-matching-epics.md) (E17 to E24).

## Milestone goal

Give a person efficient control over every uncertain decision, and keep a permanent record.

## What M2 gives us

A person can already list what is waiting, approve or reject it, and map or match by hand, from the command line. Thresholds apply what is sure enough. What is missing: nothing says who decided or why, a changed decision overwrites the earlier one, the list is long and unordered by importance, and there is no screen.

## Epic overview

| # | Epic | Why it matters | Depends on |
|---|---|---|---|
| E25 | The record of decisions | Everything a reviewer does must be attributable and stay so | E22 |
| E26 | The review queue and its evidence | A reviewer's time goes to what matters most | E22 |
| E27 | Correcting, bulk decisions and undo | Thousands of pairs cannot be decided one at a time, and mistakes happen | E25, E26 |
| E28 | Conflicting decisions | Two reviewers can disagree | E25 |
| E29 | The backend API | A screen needs one way to the same logic the command line uses | E26, E27 |
| E30 | The review screen | Most reviewers will not use a command line | E29 |
| E31 | Progress and tracing | A lead needs to know what is left and why a figure says what it says | E25, E26 |

---

## E25: The record of decisions

**Goal:** Who decided what, when and why, for good.

**Capabilities**
- Every mapping, match and setting decision adds an entry that cannot be changed or removed.
- What a threshold applied is recorded as such, apart from what a person decided.
- The record can be listed, for a firm or for one item.

**Done when**
- After any sequence of decisions, the record alone says what was decided, by whom and in what order.

**Out of scope:** signing in and proving who someone is (M6).

---

## E26: The review queue and its evidence

**Goal:** What waits for a person, most important first, with what is needed to decide.

**Capabilities**
- Uncertain mappings and matches in one queue, ordered by how much depends on them.
- For each, the source rows side by side and the reason for the suggestion.

**Done when**
- A reviewer can work the queue from the top and decide each item without looking elsewhere.

---

## E27: Correcting, bulk decisions and undo

**Goal:** Decide many at once, and take back what was wrong.

**Capabilities**
- A suggestion can be accepted, changed or rejected, and a group split.
- Items that repeat one pattern can be decided together, after seeing what that covers.
- A past decision can be reversed, with the model updated.

**Done when**
- Any decision can be reversed and the model is as if it had not been made.

---

## E28: Conflicting decisions

**Goal:** Disagreement is visible, not silently overwritten.

**Capabilities**
- The latest decision applies, the earlier one stays on record, and the item is flagged for a lead to confirm.

**Done when**
- Two reviewers disagreeing on one item produces a flag that a lead can clear.

**Out of scope:** approval workflows.

---

## E29: The backend API

**Goal:** One programmatic way to the queue, the decisions and the record.

**Capabilities**
- Read the queue, evidence and history; decide, correct and undo.
- The same rules as the command line, from the same code.

**Done when**
- Everything a reviewer can do from the command line can be done through the API.

**Out of scope:** authentication and hosting (M6).

---

## E30: The review screen

**Goal:** Review without a command line.

**Capabilities**
- The queue, the side-by-side evidence, and the decisions, on screens.

**Done when**
- A demo firm's queue can be worked from the screen alone.

---

## E31: Progress and tracing

**Goal:** Know what is left, and why the data says what it says.

**Capabilities**
- How much is resolved, what remains and what blocks completion.
- From a value in the model to its source rows and the decisions that shaped it.

**Done when**
- A lead can see the state of a firm's review in one place.

---

## Suggested order

E25, then E26, E27 and E28; then E29 and E30; E31 last.

## Decisions

| Question | Decision | Affects |
|---|---|---|
| Who is the reviewer, without sign-in? | The name given, else the account the command runs under. Proving identity is M6. | E25, E29 |
| Conflicting decisions | [Settled in the roadmap](../../ROADMAP.md#decisions): the latest applies and is flagged. | E28 |
