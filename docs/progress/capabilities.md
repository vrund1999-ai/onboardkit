# Capability and milestone progress

Status of every capability in the [roadmap](../../ROADMAP.md), rolled up into milestones. A capability's status is derived from the epics that deliver it. See [how tracking works](README.md).

**Last updated:** 2026-12-31

## Milestones

| Milestone | Title | Capabilities done | Status | Breakdown |
|---|---|---|---|---|
| M0 | Foundation and realistic test data | 6 / 6 | Done | Epics and stories defined |
| M1 | Ingestion and a single clean data model | 7 / 7 | Done | Epics and stories defined. Measured against the answer key (E16): see [scores](../scores.md) |
| M2 | AI-assisted mapping and entity matching | 3 / 8 | In progress | Stories written for E17 to E24 |
| M3 | Human review and audit trail | 9 / 9 | Done | Epics and stories defined |
| M4 | Reconciliation and exceptions | 8 / 8 | Done | Epics and stories defined |
| M5 | Client-ready reporting | 0 / 8 | In progress | Epics defined; stories for E36 |
| M6 | Operating at scale and sharing the story | 0 / 6 | Not started | Not broken down yet |

## M0: Foundation and realistic test data

**Goal:** Have a safe, repeatable way to develop and demonstrate the product without real client data.

| Capability | Delivered by | Status | Notes |
|---|---|---|---|
| Generate realistic, messy multi-source data for a fictional firm | [E1](../epics/m0-foundation-epics.md#e1-fictional-firm-and-shared-vocabulary), [E2](../epics/m0-foundation-epics.md#e2-multi-source-messy-exports) | Done | E1 and E2 done |
| Control the kinds and amount of mess | [E3](../epics/m0-foundation-epics.md#e3-controllable-mess) | Done | E3 done |
| Reproduce a dataset on demand | [E4](../epics/m0-foundation-epics.md#e4-reproducible-datasets) | Done | E4 done |
| Know the "right answer" for each dataset | [E5](../epics/m0-foundation-epics.md#e5-ground-truth) | Done | E5 done |
| Automated quality checks on every change | [E6](../epics/m0-foundation-epics.md#e6-automated-quality-gate) | Done |  |
| Clear contributor guidance | [E7](../epics/m0-foundation-epics.md#e7-contributor-experience) | Done |  |

## M1: Ingestion and a single clean data model

**Goal:** Bring every source into one consistent representation without losing where each value came from.

| Capability | Delivered by | Status | Notes |
|---|---|---|---|
| Accept CSV and Excel files from multiple sources | [E10](../epics/m1-ingestion-epics.md#e10-file-intake) | Done | E10 done |
| Handle real-world file quirks | [E11](../epics/m1-ingestion-epics.md#e11-real-world-file-handling) | Done | E11 done |
| Define the common model for clients, households, accounts, holdings, and balances | [E8](../epics/m1-ingestion-epics.md#e8-common-data-model), [E9](../epics/m1-ingestion-epics.md#e9-holdings-in-the-test-data) | Done | E8 and E9 done |
| Standardize formats | [E12](../epics/m1-ingestion-epics.md#e12-standardized-values) | Done | E12 done |
| Preserve lineage | [E13](../epics/m1-ingestion-epics.md#e13-lineage) | Done |  |
| Keep each firm's data separate | [E14](../epics/m1-ingestion-epics.md#e14-separate-firms) | Done | E14 done |
| Report on data quality at intake | [E15](../epics/m1-ingestion-epics.md#e15-intake-quality-report) | Done | E15 done |

## M2: AI-assisted mapping and entity matching

**Goal:** Cut the manual effort of figuring out what each column means and which records are the same entity.

| Capability | Delivered by | Status | Notes |
|---|---|---|---|
| Propose a mapping from each source column to the common model | [E17](../epics/m2-mapping-and-matching-epics.md#e17-unfamiliar-files-in-the-test-data), [E19](../epics/m2-mapping-and-matching-epics.md#e19-column-mapping-suggestions) | In progress |  |
| Propose likely matches between records | [E20](../epics/m2-mapping-and-matching-epics.md#e20-matching-by-rules), [E21](../epics/m2-mapping-and-matching-epics.md#e21-judgment-for-uncertain-matches) | In progress |  |
| Separate confident from uncertain suggestions | [E22](../epics/m2-mapping-and-matching-epics.md#e22-confidence-approval-and-applying) | Done |  |
| Never silently merge uncertain records | [E22](../epics/m2-mapping-and-matching-epics.md#e22-confidence-approval-and-applying) | Done |  |
| Reuse what has been learned | [E23](../epics/m2-mapping-and-matching-epics.md#e23-remembering-confirmed-mappings) | Done |  |
| Keep numeric work out of the model | [E18](../epics/m2-mapping-and-matching-epics.md#e18-a-safe-way-to-ask-the-ai-service), [E20](../epics/m2-mapping-and-matching-epics.md#e20-matching-by-rules) | In progress |  |
| Measure suggestion quality | [E24](../epics/m2-mapping-and-matching-epics.md#e24-measuring-suggestion-quality) | Blocked | Needs one billed recording run |
| Degrade gracefully | [E18](../epics/m2-mapping-and-matching-epics.md#e18-a-safe-way-to-ask-the-ai-service), [E22](../epics/m2-mapping-and-matching-epics.md#e22-confidence-approval-and-applying) | In progress |  |

## M3: Human review and audit trail

**Goal:** Give a person efficient control over every uncertain decision, and keep a permanent record.

| Capability | Delivered by | Status | Notes |
|---|---|---|---|
| Review queue of pending decisions | [E26](../epics/m3-review-and-audit-epics.md#e26-the-review-queue-and-its-evidence), [E29](../epics/m3-review-and-audit-epics.md#e29-the-backend-api), [E30](../epics/m3-review-and-audit-epics.md#e30-the-review-screen) | Done |  |
| Accept, correct, or reject a suggestion | [E27](../epics/m3-review-and-audit-epics.md#e27-correcting-bulk-decisions-and-undo) | Done |  |
| See the evidence behind a suggestion | [E26](../epics/m3-review-and-audit-epics.md#e26-the-review-queue-and-its-evidence), [E30](../epics/m3-review-and-audit-epics.md#e30-the-review-screen) | Done |  |
| Resolve many similar items at once | [E27](../epics/m3-review-and-audit-epics.md#e27-correcting-bulk-decisions-and-undo) | Done |  |
| Record every decision | [E25](../epics/m3-review-and-audit-epics.md#e25-the-record-of-decisions) | Done |  |
| Undo and revisit decisions | [E27](../epics/m3-review-and-audit-epics.md#e27-correcting-bulk-decisions-and-undo) | Done |  |
| Handle conflicting decisions | [E28](../epics/m3-review-and-audit-epics.md#e28-conflicting-decisions) | Done |  |
| Track review progress | [E31](../epics/m3-review-and-audit-epics.md#e31-progress-and-tracing) | Done |  |
| Trace any output back to source | [E31](../epics/m3-review-and-audit-epics.md#e31-progress-and-tracing) | Done |  |

## M4: Reconciliation and exceptions

**Goal:** Surface where the sources disagree so problems are found before the client does.

| Capability | Delivered by | Status | Notes |
|---|---|---|---|
| Detect missing records across systems | [E32](../epics/m4-reconciliation-and-exceptions-epics.md#e32-finding-disagreements), [E35](../epics/m4-reconciliation-and-exceptions-epics.md#e35-the-rest-of-the-comparisons) | Done |  |
| Detect value disagreements | [E32](../epics/m4-reconciliation-and-exceptions-epics.md#e32-finding-disagreements), [E35](../epics/m4-reconciliation-and-exceptions-epics.md#e35-the-rest-of-the-comparisons) | Done |  |
| Apply tolerances sensibly | [E32](../epics/m4-reconciliation-and-exceptions-epics.md#e32-finding-disagreements) | Done | Balance rounding; dates of the figures are not compared |
| Classify and prioritize exceptions | [E33](../epics/m4-reconciliation-and-exceptions-epics.md#e33-working-the-exceptions) | Done |  |
| Manage exception resolution | [E33](../epics/m4-reconciliation-and-exceptions-epics.md#e33-working-the-exceptions) | Done |  |
| Define which source wins | [E34](../epics/m4-reconciliation-and-exceptions-epics.md#e34-source-rules-and-health) | Done | Account figures only; people data is not compared yet |
| Summarize reconciliation health | [E34](../epics/m4-reconciliation-and-exceptions-epics.md#e34-source-rules-and-health) | Done |  |
| Re-run after corrections | [E33](../epics/m4-reconciliation-and-exceptions-epics.md#e33-working-the-exceptions) | Done |  |

## M5: Client-ready reporting

**Goal:** Deliver output an advisor can open, understand, and act on immediately.

| Capability | Delivered by | Status | Notes |
|---|---|---|---|
| Household summary workbook | [E36](../epics/m5-client-ready-reporting-epics.md#e36-the-household-summary-workbook) | In progress |  |
| Client-ready minimum | [E37](../epics/m5-client-ready-reporting-epics.md#e37-what-a-first-client-conversation-needs) | Not started |  |
| Exceptions view | [E38](../epics/m5-client-ready-reporting-epics.md#e38-the-exceptions-view) | Not started |  |
| "What changed" view | [E39](../epics/m5-client-ready-reporting-epics.md#e39-what-changed) | Not started |  |
| Professional presentation | [E40](../epics/m5-client-ready-reporting-epics.md#e40-presentation-and-the-firms-own-words) | Not started |  |
| Firm-specific branding and labels | [E40](../epics/m5-client-ready-reporting-epics.md#e40-presentation-and-the-firms-own-words) | Not started |  |
| Reproducible reports | [E36](../epics/m5-client-ready-reporting-epics.md#e36-the-household-summary-workbook) | In progress |  |
| Clear status of the data | [E37](../epics/m5-client-ready-reporting-epics.md#e37-what-a-first-client-conversation-needs) | Not started |  |

## M6: Operating at scale and sharing the story

**Goal:** Make the toolkit dependable across many firms and communicate the approach clearly.

| Capability | Delivered by | Status | Notes |
|---|---|---|---|
| Onboard a new firm with configuration, not new code | Not broken down yet | Not started |  |
| Run end to end with minimal setup | Not broken down yet | Not started |  |
| Protect sensitive data | Not broken down yet | Not started |  |
| Monitor and diagnose runs | Not broken down yet | Not started |  |
| Handle larger and repeated loads | Not broken down yet | Not started |  |
| Deployment write-up | Not broken down yet | Not started |  |
