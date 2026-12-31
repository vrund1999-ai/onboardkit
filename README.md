# onboardkit

Toolkit for onboarding an advisor firm's messy CSV/Excel exports into one clean, reconciled data model, with AI-assisted column mapping, a human review step, and client-ready Excel output.

> **Status:** milestones M0 and M1 are built: a reproducible synthetic data generator with ground truth, and a command line that loads a firm's exports into PostgreSQL, puts every value in one form, traces it back to its cell, reports what needs a person and [scores itself against the answer key](docs/scores.md). Matching by rules, the first part of M2, is built too; AI-assisted mapping and judgment, review, reconciliation and the Excel output (M2 to M5) are planned. Progress is tracked in [docs/progress/](docs/progress/README.md). All data is synthetic.

## The problem

When an independent advisory firm moves onto a new platform, its data rarely arrives clean. It is spread across exports from a custodian, a CRM, and a hand-maintained Excel "book of business", and those sources disagree:

- Column names and formats differ per source (`Acct #`, `account_number`, `AcctNo`).
- The same client appears under several spellings (`J. Smith`, `John Smith Jr.`).
- Households are duplicated, split, or missing.
- Dates come in multiple formats, and balances do not match across systems.

Each firm is different, so the usual answer is a one-off script per client that nobody can reuse. onboardkit explores a reusable alternative: a mapping and reconciliation engine that adapts to each firm's exports and keeps a person in the loop.

## What it does

The four steps below are the product direction. Today the first works, as does the part of the second that puts values into one form; the rest is planned.

1. **Ingest.** Read messy CSV and Excel files from several simulated sources, each in a different shape.
2. **Map and normalize.** An LLM proposes column mappings and likely entity matches. Low-confidence matches go to a review screen where a person accepts or corrects them. Every decision is logged.
3. **Reconcile.** Compare sources and flag discrepancies, such as an account present at the custodian but missing from the CRM, or balances that differ between systems.
4. **Report.** Produce a formatted Excel workbook for the advisor: a household summary, an exceptions tab, and a "what changed" tab.

## Design principles

- **Human in the loop.** The model suggests; a person decides. Nothing low-confidence is merged silently.
- **Deterministic where it counts.** Numbers, joins, and comparisons are done in code, not by the model.
- **Auditable.** Mapping decisions, merges, and overrides are recorded so any output can be traced back to its source rows.
- **Reusable over one-off.** Per-firm differences live in configuration and learned mappings, not forked scripts.
- **Synthetic data only.** No real client or firm data is used anywhere in this repo.

## Stack

In use: Python, PostgreSQL, SQLAlchemy, Alembic, Typer, openpyxl, Docker, GitHub Actions. FastAPI and Streamlit (the review API and screen) and the Claude API.

## Quick start

You need Git, [uv](https://docs.astral.sh/uv/) (it fetches Python 3.12 itself) and, for the database, [Docker](https://docs.docker.com/get-docker/) with Compose.

```bash
git clone https://github.com/vrund1999-ai/onboardkit.git
cd onboardkit
uv sync
uv run onboardkit-gen generate --preset typical --size sample --seed 42
```

This writes a small, messy, multi-source dataset (clients, households, accounts, balances, and holdings, with its answer key) under `data/generated/`. The same command always produces the same files. Add `--unfamiliar believable` for files with headers the product does not know yet. Then load it, clean it and see what needs a person:

```bash
docker compose up -d --wait db
uv run onboardkit db upgrade
uv run onboardkit ingest data/generated/typical-sample-s42-937ab0dd/exports --firm "Lantern Ridge Wealth Partners"
uv run onboardkit standardize 1 --firm "Lantern Ridge Wealth Partners"
uv run onboardkit report 1 --firm "Lantern Ridge Wealth Partners"
```

`1` is the submission number that `ingest` prints; it is 1 on a new database. See the [getting started guide](docs/getting-started.md) for details and troubleshooting, and the [demo walkthrough](docs/demo-walkthrough.md) for a tour of the data.

## Roadmap

| Milestone | Scope |
|---|---|
| M0 | Repo scaffold, CI, synthetic generator for messy multi-source exports |
| M1 | Ingestion and normalization into a Postgres data model |
| M2 | AI-assisted column mapping and entity matching, with confidence scores |
| M3 | Review UI and decision audit log |
| M4 | Reconciliation checks and exception reporting |
| M5 | Client-ready Excel output |
| M6 | Deployment write-up: discovery notes, tradeoffs, debugging story, and what would move into a shared platform |

## Repository layout

```
src/onboardkit/datagen/   the synthetic data generator and its command line (onboardkit-gen)
src/onboardkit/           the product and its command line (onboardkit): intake, standardizing,
                          lineage, reports and scoring
tests/                    unit, integration and guard tests
scripts/                  maintenance scripts (mess catalogue, recorded checksums and scores)
docs/                     guides, glossary, fictional firm profile, epics, stories, progress
data/generated/           generated datasets (git-ignored)
.github/                  CI workflow, pull request template, Dependabot
```

Later milestones add mapping, matching, reconciliation and client reporting under `src/onboardkit/`, plus an API and review screens.

## Documentation

- [Getting started](docs/getting-started.md) and [demo walkthrough](docs/demo-walkthrough.md)
- [Contributing](CONTRIBUTING.md), [architecture](docs/architecture.md) and [testing](docs/testing.md)
- [Scores against the answer key](docs/scores.md)
- [Roadmap](ROADMAP.md), [progress](docs/progress/README.md), [epics](docs/epics/) and [stories](docs/stories/)
- [Glossary](docs/glossary.md), [fictional firm](docs/fictional-firm.md) and [source systems](docs/source-systems.md)
- [Mess catalogue](docs/mess-catalogue.md) and [generator changelog](docs/datagen-changelog.md)

## License

To be added.
