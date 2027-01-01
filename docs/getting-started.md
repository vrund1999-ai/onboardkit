# Getting started

From a clean machine to a generated sample dataset and passing checks. All data is synthetic.

## Prerequisites

- **Git**
- **uv**, the Python package manager. It downloads Python 3.12 itself, so you do not install Python separately.

Supported platforms: Windows 10 or 11, Linux, macOS.

Install uv:

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Close and reopen your terminal afterwards so `uv` is on the path.

## Get the code

```bash
git clone https://github.com/vrund1999-ai/onboardkit.git
cd onboardkit
```

## Install

```bash
uv sync
```

This creates a `.venv` folder with Python 3.12 and every dependency at the locked versions. The generator needs nothing else and no environment variables. The database (below) is only needed for database work and its tests.

## Start the database (optional)

Needed for the product commands (`onboardkit`) and the database tests; the generator works without it. Install [Docker](https://docs.docker.com/get-docker/) with Compose, then from the repository root:

```bash
docker compose up -d db
docker compose ps
```

This starts PostgreSQL 16 on `localhost:5432` with the database, user and password all `onboardkit`. These are local-only values. `ps` shows the service as `healthy` after a few seconds.

To use another server, set `ONBOARDKIT_DATABASE_URL`, for example `postgresql+psycopg://user:password@host:5432/dbname`. The user must be allowed to create databases, because the tests create a throwaway one and drop it afterwards.

`docker compose down` stops the database and keeps its data; `docker compose down -v` also deletes the data.

Create the tables, or bring them up to date after pulling changes:

```bash
uv run onboardkit db upgrade
uv run onboardkit db current
```

## Check the install

Run the four checks. Each should finish without errors:

```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest
```

Expected last lines (counts grow as the project does):

```
All checks passed!
94 files already formatted
Success: no issues found in 42 source files
637 passed in 300s
```

Without a running database the `db` tests are skipped and say why. The full test run takes a few minutes. For a quicker loop, skip the slow tests with `uv run pytest -m "not slow"`. See [testing](testing.md).

## Generate your first dataset

```bash
uv run onboardkit-gen generate --preset typical --size sample --seed 42
```

Expected output:

```
dataset: typical-sample-s42-937ab0dd
path: data/generated/typical-sample-s42-937ab0dd
households: 15
persons: 27
accounts: 43
events.coverage: 19
events.mess: 90
rows.custodian: 43
rows.crm: 70
rows.book_of_business: 32
```

The same preset, size and seed always produce the same dataset id, so yours should match. Files land in `data/generated/`, which git ignores.

To see what happens to files the product has not seen, add `--unfamiliar believable` (or `unclear`, with headers such as `FN` and `AN`). The columns are renamed and reordered and a few meaningless ones are added, so `onboardkit ingest` does not recognize the files and exits with code 3. `truth/column_mappings.csv` says what each column really is.

## Look at the result

```
data/generated/typical-sample-s42-937ab0dd/
  manifest.json                 every file with its checksum
  exports/
    custodian/custodian_accounts.csv
    crm/crm_contacts.csv, crm_linked_accounts.csv
    book_of_business/book_of_business.xlsx
  truth/                        the answer key (what the exports should reconcile to)
```

Check the dataset is intact, then see its summary:

```bash
uv run onboardkit-gen verify data/generated/typical-sample-s42-937ab0dd
uv run onboardkit-gen show data/generated/typical-sample-s42-937ab0dd
```

List the available presets with:

```bash
uv run onboardkit-gen presets
```

The `exports/` folder is what an onboarding tool would receive. `truth/` is only for checking answers and is never an input.

## Submit the exports

With the database running and up to date, load a dataset's `exports/` folder for a firm:

```bash
uv run onboardkit ingest data/generated/typical-sample-s42-937ab0dd/exports --firm "Lantern Ridge Wealth Partners"
uv run onboardkit submissions list --firm "Lantern Ridge Wealth Partners"
uv run onboardkit submissions show 1 --firm "Lantern Ridge Wealth Partners"
```

Each file is listed with its source, outcome and row count. Rows are stored exactly as written and marked as data, header, blank and so on; nothing is cleaned yet. CSV files may be UTF-8, UTF-16 with a byte order mark, or Windows-1252, and the output says when the last was assumed. Running the same command again changes nothing. If a file is not recognized, state its source with `--source PATH=KIND` (`custodian`, `crm` or `book_of_business`). The command exits `3` when the submission was stored but a file was not loaded.

Submit only the `exports/` folder: a folder holding `truth/` is refused.

A firm's name is matched ignoring case and repeated spaces, in every command, and keeps the spelling it was first given. `ingest` says when it creates a firm. To see them all:

```bash
uv run onboardkit firms list
```

Then turn the values into one form (dates, amounts, account numbers, names and so on):

```bash
uv run onboardkit standardize 1 --firm "Lantern Ridge Wealth Partners"
```

It reports, per file, how many values were read, changed and flagged; `--show-flags` lists the flagged ones. It then fills the households, clients, accounts, balances and holdings of the [common model](data-model.md), and prints how many of each. The originals are kept. The rules are in [standardization.md](standardization.md).

To see the cell behind each value of an account, client, household or security, name it the way any source does (an account number, contact id, household id or symbol):

```bash
uv run onboardkit trace value account MC618-968 --firm "Lantern Ridge Wealth Partners"
```

`--fact type` shows one fact only. Where another source also states a fact, its cell is listed as not used.

To go the other way, from a row of a submitted file to what became of it:

```bash
uv run onboardkit trace row custodian/custodian_accounts.csv 4 --firm "Lantern Ridge Wealth Partners"
```

Add `--sheet` for a workbook with several sheets, and `--submission` for an earlier submission.

To see that every row of a submission is accounted for:

```bash
uv run onboardkit report 1 --firm "Lantern Ridge Wealth Partners"
```

Each file shows how many rows were read and how many of them were used, not fully used (with the reason), added nothing new, or are not data (headers, blank lines and so on). The report then lists what needs a person: flagged values, required facts the model lacks, and keys a source uses twice. `--rows` lists the rows behind every count.

To send the report to someone, save it as a web page. It has everything, needs no network, and holds client names and account numbers, so treat it as you would the exports:

```bash
uv run onboardkit report 1 --firm "Lantern Ridge Wealth Partners" --out intake-report.html
```

An existing file is only replaced with `--overwrite`. The report is about the submission the model was last built from.

A generated dataset comes with an answer key, so you can check that no row was lost and that every fact cites a row about the right thing, and see how many values were read correctly. Give the dataset's folder, the one holding `exports/` and `truth/`:

```console
uv run onboardkit score 1 data/generated/typical-sample-s42-937ab0dd --firm "Lantern Ridge Wealth Partners"
```

Each value is correct, flagged for a person, different because the source says something else (a typo, a stale balance), or wrong. Only the last is a mistake of onboardkit's, and each is listed with its cell. It refuses a submission of other files than the dataset's. Real exports have no answer key, so this is for synthetic data only.

To find which rows speak of the same person or household, match the standardized submission and list the candidates with their evidence:

```console
uv run onboardkit match 1 --firm "Lantern Ridge Wealth Partners"
uv run onboardkit matches --firm "Lantern Ridge Wealth Partners" --verdict uncertain
uv run onboardkit score-matches data/generated/typical-sample-s42-937ab0dd --firm "Lantern Ridge Wealth Partners"
```

Matching uses rules only and changes nothing in the model. Initials and nicknames are left `uncertain`; with `ONBOARDKIT_AI=live` (billed), `uv run onboardkit judge --firm "Lantern Ridge Wealth Partners"` asks the AI service about them and `matches` shows its answer beside the pair. The last command counts, against a synthetic dataset's answer key, the pairs of rows found, missed and wrongly matched, and how many matches each merge threshold would let through and how many of those are wrong.

`uv run onboardkit review list --firm "Lantern Ridge Wealth Partners"` shows everything that waits for you, what matters most first: files that need a mapping, then person pairs by the money in the accounts they name. `uv run onboardkit review show NUMBER --firm ...` shows both records of a pair with their rows as submitted, what speaks for and against, and what was decided before.

Say which matches are right. `merge waiting` lists what nobody has decided on, each with a number:

```console
uv run onboardkit merge waiting --firm "Lantern Ridge Wealth Partners" --kind person
uv run onboardkit merge approve 1 2 --firm "Lantern Ridge Wealth Partners"
uv run onboardkit merge reject 3 --firm "Lantern Ridge Wealth Partners"
uv run onboardkit merge decisions --firm "Lantern Ridge Wealth Partners"
```

Use the numbers `merge waiting` printed. `review patterns` counts the waiting person pairs by the rule that made them; `review approve-all --rule NAME` and `reject-all` show what they would decide, and decide with `--yes`, leaving any pair where another record conflicts. `review split MENTION` takes one record out of the group it is in and keeps the others together. `uv run onboardkit serve` offers the same over HTTP on this machine only, with its routes described at `http://127.0.0.1:8000/docs`. There is no sign-in, so do not expose it further. `uv run onboardkit screen` opens the review screen at `http://127.0.0.1:8501`, which does all of this without the command line. `review progress` shows what is resolved, what waits and what blocks completion, and `trace value` also lists the decisions about the rows it cites. When one reviewer's decision differs from another's, the latest applies and the item is flagged: `review conflicts` lists these, and `review confirm NUMBER` clears one. `merge undo NUMBER` takes a decision back, and `merge undo-pair` one made by hand; the pair waits again. `merge same` and `merge different` decide on any two mentions, named `file:row:slot` (for example `crm/crm_contacts.csv:2:contact`). Decisions are kept when you match again, and change the model only when you apply them:

```console
uv run onboardkit merge apply --firm "Lantern Ridge Wealth Partners"
```

Two CRM contacts approved as one person become one client that answers to both ids, and an approved custodian owner makes the client an owner of that account (a book adult adds no ownership: being named on a household line does not say they own the account). To take a merge apart, reject the pair and apply again. `standardize` applies the decisions too. Household decisions are not applied.

`reconcile show` lists where the sources disagree: accounts one of them lacks, and balances, account types, status, registration and owners stated differently, and people and households a source lacks, with the custodian believed first, then the CRM, then the book. A balance within $1 or 0.1 percent is marked, and `--material` leaves it out. On a synthetic dataset, `score-exceptions` compares the list with the answer key:

The list is ordered by severity and names each exception, for example `MC143753:balance:book_of_business`. `reconcile assign`, `note`, `accept`, `fixed` and `reopen` take that name and `--by`, and `reconcile history` lists what was done. The record is kept through a rebuild; a changed value reopens what was accepted, and a later submission that still shows what was marked fixed reopens it.

A firm can change whom it believes with `reconcile rules set --order crm,custodian,book_of_business` (`default` restores it). This changes the list, not the values the model holds. `reconcile health` shows, for each submission the model was built from, how many accounts agree and what stands against each source.

`workbook write --firm ... --out summary.xlsx` writes the household summary: an overview with totals and a sheet for each household, with each balance taken from the source the firm believes. While anything waits for review, every sheet says it is a draft, and open high-severity exceptions are listed with their household. `workbook exceptions --firm ... --out open.xlsx` writes every exception to a separate file for the firm's own people. `workbook changes --firm ... --out changes.xlsx` shows where each balance was read from, what was cleaned, which rows were combined and what was decided.

```console
uv run onboardkit reconcile show --firm "Lantern Ridge Wealth Partners"
uv run onboardkit score-exceptions data/generated/typical-sample-s42-937ab0dd --firm "Lantern Ridge Wealth Partners"
```

Nothing is applied without a person until you set a threshold for the firm. The merge threshold may not be lower than the mapping one:

```console
uv run onboardkit settings set --mapping 0.95 --merge 0.95 --firm "Lantern Ridge Wealth Partners"
uv run onboardkit merge apply --firm "Lantern Ridge Wealth Partners"
uv run onboardkit settings show --firm "Lantern Ridge Wealth Partners"
```

`merge apply` then also applies the rules' person matches at or above it, never one the rules kept apart because another record conflicts, and never one you rejected. `merge decisions` shows which pairs were applied by the threshold, and `settings set --merge off` followed by `merge apply` takes them back. A suggested mapping whose every column reaches the mapping threshold is approved as it is suggested. The AI service's opinion on a pair never applies anything.

Every decision is kept, with who made it, when and why. Give your name with `--by` (or set `ONBOARDKIT_REVIEWER`) and a reason with `--why`:

```console
uv run onboardkit history --firm "Lantern Ridge Wealth Partners"
```

What a merge threshold applies, and what it later takes back, is on the record too, as `threshold`. `--about` narrows it to entries naming a file or a mention. An entry can never be changed or deleted.

A file whose headers intake does not know is mapped by hand. Submit it saying whose export it is, then print its mapping, edit it, and approve it:

```console
uv run onboardkit-gen generate --preset typical --size sample --seed 42 --unfamiliar believable
uv run onboardkit ingest <dataset>/exports --firm "New Firm" --source custodian/custodian_accounts.csv=custodian
uv run onboardkit mapping show 2 --firm "New Firm" --file custodian/custodian_accounts.csv > mapping.yaml
uv run onboardkit mapping set 2 mapping.yaml --firm "New Firm"
uv run onboardkit mapping approve 2 --firm "New Firm" --file custodian/custodian_accounts.csv
uv run onboardkit standardize 2 --firm "New Firm"
```

Instead of writing the mapping yourself, the AI service can suggest it: set `ONBOARDKIT_AI=live` (billed; see [the AI service](ai-service.md)), run `uv run onboardkit mapping suggest 2 --firm "New Firm"`, check each file with `mapping show`, and approve it. Nothing suggested is applied unless you approve it or the firm has a mapping threshold.

To take an approved mapping back, `uv run onboardkit mapping withdraw 2 --file ...`: the file waits for a mapping again, its rows leave the model, and match candidates that named them are dropped.

A mapping you approve is remembered. When any firm submits a file with the same kind of source and the same column headers, `mapping suggest` offers it without asking the service, so this works with `ONBOARDKIT_AI` off. Only the layout and what each header stands for carry over.

`<dataset>` is the folder the first command prints, and `2` the submission number `ingest` prints. Nothing changes before `approve`. In Windows PowerShell write the file with `| Out-File -Encoding utf8 mapping.yaml`.

## Troubleshooting

| Problem | Fix |
|---|---|
| `uv` is not found after installing | Close and reopen the terminal so the path is refreshed. |
| PowerShell refuses to run the installer | The installer command above passes `-ExecutionPolicy ByPass` for that one command; run it exactly as shown. |
| Path too long errors on Windows | Clone into a short folder such as `C:\src`, or enable long paths (`git config --global core.longpaths true`, and the Windows "Enable Win32 long paths" setting). |
| `error: ... use --overwrite to replace it` (exit code 3) | The dataset already exists. Add `--overwrite` to replace it, or pick another `--out` folder. |
| Database tests are skipped | Start the database with `docker compose up -d db`, then rerun. |
| `docker compose up` says port 5432 is already in use | Another PostgreSQL is running on this machine. Stop it, or point `ONBOARDKIT_DATABASE_URL` at it if it is version 16. |
| A test about checksums fails | Usually different dependency versions. Run `uv sync --locked` and try again. |

## Next steps

- [Testing](testing.md): how tests are organised.
- [Roadmap](../ROADMAP.md): what comes next.
- [Glossary](glossary.md): terms used throughout.
