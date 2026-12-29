# M2: AI-assisted mapping and entity matching — Epics

This document breaks the M2 milestone from the [roadmap](../../ROADMAP.md) into epics. Like the roadmap, it describes business capabilities and outcomes, not implementation. Stories, with technical detail, are written per epic when work on it is about to start.

All data is synthetic. No real client or firm data is used anywhere.

Epic numbering continues from [M1](m1-ingestion-epics.md) (E8 to E16).

## Milestone goal

Cut the manual effort of figuring out what each column means and which records are the same entity.

## What M1 gives us

M1 reads three known file layouts, puts their values in one form, and connects rows only by exact keys. Two things are therefore missing:

- A file whose headers are not one of the known layouts is stored but not understood.
- Two records of one person or household stay two: nothing is matched by name.

The answer key already records which rows are the same entity, with a difficulty for each, and what every column means. But every generated dataset uses the same headers, so there is nothing yet for a mapping suggestion to be tried on. E17 adds that first.

## Epic overview

| # | Epic | Why it matters | Depends on |
|---|---|---|---|
| E17 | Unfamiliar files in the test data | Mapping cannot be built or measured on headers the product already knows | M1 |
| E18 | A safe way to ask the AI service | Everything that uses the service shares what is sent, how it is tested, and what happens without it | M1 |
| E19 | Column mapping suggestions | Working out what columns mean is the first manual cost of a new firm | E17, E18 |
| E20 | Matching by rules | Most matches need no judgment, and code should make them | M1 |
| E21 | Judgment for uncertain matches | Nicknames, initials and renamed households need interpretation | E18, E20 |
| E22 | Confidence, approval and applying | Nothing uncertain may change data without a person | E19, E20 |
| E23 | Remembering confirmed mappings | A question answered once should not be asked again | E22 |
| E24 | Measuring suggestion quality | Shows whether suggestions can be trusted, and at what confidence | E17, E19, E21 |

---

## E17: Unfamiliar files in the test data

**Goal:** Generate firms whose exports use headers, column orders and extra columns the product has not seen, with the right answers recorded.

**Capabilities**
- A setting that renames, reorders and adds columns in the exports, from believable variations to unclear ones.
- The answer key states what each column means under its new header, including columns that mean nothing to the model.
- Existing datasets stay as they are when the setting is off.

**Done when**
- A dataset can be generated that M1 does not understand and whose answer key says what every column is.

**Out of scope:** new kinds of source.

---

## E18: A safe way to ask the AI service

**Goal:** One controlled path to the Claude API that every suggestion uses.

**Capabilities**
- A written rule for what may be sent, applied in one place.
- Answers are checked for shape before anything uses them.
- Tests and CI run without the service and without a key, from recorded answers.
- Each request and answer is kept, so a suggestion can be explained later.
- Without a key or a connection, the product says so and manual work carries on.

**Done when**
- A suggestion can be asked for, recorded, replayed, and refused cleanly when the service is away.

**Out of scope:** choosing between AI providers.

---

## E19: Column mapping suggestions

**Goal:** Every column of an unfamiliar file gets a suggested meaning.

**Capabilities**
- For each column: the suggested place in the model (or "not carried over"), a confidence, and a short reason.
- A file mapped and approved is standardized and built into the model like a known layout.
- Known layouts keep working without the service.

**Done when**
- An unfamiliar dataset from E17 goes from files to a filled model once its mapping is approved.

**Out of scope:** guessing where the header row is in a new kind of layout.

---

## E20: Matching by rules

**Goal:** Group records that plainly refer to the same person, household or account, in code.

**Capabilities**
- Candidate matches across sources and within one, from exact and normalized facts (identifiers, names, dates of birth, contact details, account ownership).
- Each candidate shows the evidence for and against it, and a confidence.
- Comparisons of numbers and dates happen here, never in the AI service.

**Done when**
- The easy matches of the answer key are found without the service.

**Out of scope:** applying a match (E22).

---

## E21: Judgment for uncertain matches

**Goal:** Use the service only where rules cannot decide.

**Capabilities**
- Candidates the rules leave uncertain are sent with their evidence, within E18's rule for what may be sent.
- The answer adds a confidence and a reason; it never merges anything by itself.

**Done when**
- Hard cases of the answer key (nicknames, initials, maiden names, renamed households) get a suggestion with a reason.

**Out of scope:** letting the service search the whole firm on its own.

---

## E22: Confidence, approval and applying

**Goal:** Confident suggestions are applied; the rest wait for a person.

**Capabilities**
- Separate thresholds for mappings and merges, set per firm, with conservative defaults and merges stricter.
- Below the threshold nothing changes until a person approves it.
- A person can list what is waiting, approve or reject it, and map or match by hand, from the command line.
- An applied merge keeps every source record and can be taken apart again.

**Done when**
- On a demo dataset, no merge below the threshold has happened without an approval, and a test proves it.

**Out of scope:** the review queue, screens, decision history across reviewers, and conflicts between reviewers (M3).

---

## E23: Remembering confirmed mappings

**Goal:** A confirmed mapping is offered again.

**Capabilities**
- When the same file shape appears again, for this firm or another, the confirmed mapping is offered first, without asking the service.
- Only mappings are reused, never a firm's data or its merges.

**Done when**
- The second submission of an unfamiliar layout needs no service call and no new answers.

**Out of scope:** learning from merge decisions.

---

## E24: Measuring suggestion quality

**Goal:** Know how often suggestions are right, at each confidence.

**Capabilities**
- Mapping suggestions scored against the column key; match suggestions against the match key, by difficulty.
- For merges, wrong merges are counted apart from missed ones.
- Scores recorded and guarded as M1's are, from recorded answers.
- What would be applied automatically at the default thresholds, and how much of it is wrong.

**Done when**
- The scores are recorded, a change fails the build, and the default thresholds are chosen from them.

**Out of scope:** tuning prompts per firm.

---

## Suggested order

1. **Start together:** E17 (unfamiliar files), E18 (the AI service) and E20 (matching by rules).
2. **Then:** E19 (mapping suggestions) and E21 (judgment for matches).
3. **Then:** E22 (confidence and approval), followed by E23.
4. **E24 grows alongside** E19 to E21 and finishes last, when thresholds are set.

## Milestone exit criteria

M2 is complete when:

- An unfamiliar dataset can be mapped, approved and loaded into the model.
- Records of the same person, household and account are grouped, each group with a confidence and a reason.
- Nothing below a threshold changes data without approval.
- A confirmed mapping is not asked for twice.
- Mapping and matching scores are recorded and guarded.
- Everything except the suggestions themselves works with the service switched off.

## Decisions to confirm

The [roadmap](../../ROADMAP.md#decisions) already settles thresholds (per firm, merges stricter) and the interface (command line until M3). These are still open. Each has a proposal, to be confirmed or changed before the stories of the epic that depends on it are written.

| Question | Proposal | Affects |
|---|---|---|
| What may be sent to the AI service? | Headers and a few sample values per column; for a match, the facts being compared. Never tax id digits or account numbers. The data is synthetic, but the rule should be the one a real firm would accept. | E18, E19, E21 |
| Do tests or CI call the service? | No. They replay recorded answers. Live calls happen only when a person asks, with their own key. | E18, E24 |
| How much approval does M2 include? | A plain command-line list, approve and reject. The review experience and audit trail are M3. | E22 |
| Are the default thresholds fixed now? | No. Start by applying nothing automatically, and set the defaults from E24's scores. | E22, E24 |
