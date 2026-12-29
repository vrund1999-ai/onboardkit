# M1 Stories

Implementation-ready stories for the epics in [M1: Ingestion and a single clean data model](../../epics/m1-ingestion-epics.md). Each story is its own file and carries the technical detail needed to build it.

Stories are written per epic when work on it is about to start, so this index grows over time. Written so far: E8 to E16, which is every M1 epic.

## Story index

| Story | Title | Size | Depends on |
|---|---|---|---|
| **E8: Common data model** | | | |
| [E8-S1](E8-common-data-model/E8-S1-model-definition.md) | Model definition and glossary terms | M | none |
| [E8-S2](E8-common-data-model/E8-S2-catalogue-to-model-mapping.md) | Catalogue to model mapping | M | E8-S1 |
| [E8-S3](E8-common-data-model/E8-S3-local-database-and-test-database.md) | Local PostgreSQL and test database | M | none |
| [E8-S4](E8-common-data-model/E8-S4-model-schema-and-migrations.md) | Model schema and migrations | L | E8-S1, E8-S2, E8-S3 |
| **E9: Holdings in the test data** | | | |
| [E9-S1](E9-holdings-in-test-data/E9-S1-securities-and-holdings-in-truth.md) | Securities and holdings in the truth firm | L | none |
| [E9-S2](E9-holdings-in-test-data/E9-S2-custodian-holdings-export.md) | Custodian holdings export | M | E9-S1 |
| [E9-S3](E9-holdings-in-test-data/E9-S3-holdings-answer-keys-and-mess.md) | Holdings in the answer keys and mess | M | E9-S2 |
| [E9-S4](E9-holdings-in-test-data/E9-S4-holdings-reconciliation-and-release.md) | Holdings reconciliation check and release | S | E9-S3 |
| **E10: File intake** | | | |
| [E10-S1](E10-file-intake/E10-S1-submissions-and-source-recognition.md) | Submissions and source recognition | M | E8-S4 |
| [E10-S2](E10-file-intake/E10-S2-load-rows-as-is.md) | Load file content as-is | M | E10-S1 |
| [E10-S3](E10-file-intake/E10-S3-ingest-command-and-results.md) | The ingest command and submission results | M | E10-S2 |
| **E11: Real-world file handling** | | | |
| [E11-S1](E11-file-handling/E11-S1-row-roles.md) | Row roles | M | E10-S3 |
| [E11-S2](E11-file-handling/E11-S2-households-named-once.md) | Households named once | M | E11-S1 |
| [E11-S3](E11-file-handling/E11-S3-encodings-and-lookalike-values.md) | Encodings and look-alike values | M | E11-S1 |
| **E12: Standardized values** | | | |
| [E12-S1](E12-standardized-values/E12-S1-dates-and-amounts.md) | Dates and amounts | M | E11 |
| [E12-S2](E12-standardized-values/E12-S2-identifiers-and-categories.md) | Identifiers and categories | M | E11 |
| [E12-S3](E12-standardized-values/E12-S3-names-phones-and-addresses.md) | Names, phones, and addresses | M | E11 |
| [E12-S4](E12-standardized-values/E12-S4-standardize-submissions.md) | Standardize a submission and record the changes | L | E12-S1, E12-S2, E12-S3 |
| [E12-S5](E12-standardized-values/E12-S5-build-the-model.md) | Build the model from standardized rows | L | E12-S4 |
| **E13: Lineage** | | | |
| [E13-S1](E13-lineage/E13-S1-origins-name-the-cell.md) | Every origin names its cell | M | E12 |
| [E13-S2](E13-lineage/E13-S2-where-did-this-come-from.md) | Ask where a value came from | M | E13-S1 |
| [E13-S3](E13-lineage/E13-S3-what-became-of-this-row.md) | Ask what became of a row | M | E13-S1 |
| **E14: Separate firms** | | | |
| [E14-S1](E14-separate-firms/E14-S1-one-rebuild-at-a-time.md) | One rebuild of a firm at a time | S | E12 |
| [E14-S2](E14-separate-firms/E14-S2-firm-names.md) | One name, one firm | S | E10 |
| [E14-S3](E14-separate-firms/E14-S3-prove-separation.md) | Prove two firms stay apart | S | E14-S1, E14-S2 |
| **E15: Intake quality report** | | | |
| [E15-S1](E15-intake-quality-report/E15-S1-account-for-every-row.md) | Account for every row | M | E11, E12, E13 |
| [E15-S2](E15-intake-quality-report/E15-S2-what-needs-attention.md) | Say what needs attention | M | E15-S1 |
| [E15-S3](E15-intake-quality-report/E15-S3-a-report-to-read-and-keep.md) | A report to read and keep | M | E15-S2 |
| **E16: Measured against the answer key** | | | |
| [E16-S1](E16-measured-against-the-answer-key/E16-S1-rows-and-lineage.md) | Check rows and lineage against the answer key | M | E13, E15 |
| [E16-S2](E16-measured-against-the-answer-key/E16-S2-score-the-values.md) | Score the standardized values | L | E16-S1 |
| [E16-S3](E16-measured-against-the-answer-key/E16-S3-record-and-guard-the-scores.md) | Record the scores and fail the build on a change | M | E16-S2 |

Sizes are relative: S is roughly half a day, M one to two days, L three days or more.

## Suggested build order

1. **Start together:** E8-S1 (model definition), E8-S3 (database), E9-S1 (holdings in the truth).
2. E8-S2 (mapping), E9-S2 (holdings export).
3. E8-S4 (schema), E9-S3, then E9-S4.
4. E10-S1, E10-S2, then E10-S3.
5. E11-S1, then E11-S2 and E11-S3.
6. E12-S1, E12-S2 and E12-S3 (together), then E12-S4 and E12-S5.
7. E14-S1 (a defect fix), then E13-S1, E13-S2 and E13-S3, then E14-S2 and E14-S3.
8. E15-S1, E15-S2, then E15-S3.
9. E16-S1, E16-S2, then E16-S3.

## Technical conventions (apply to every M1 story)

M0 conventions in the [M0 story README](../m0/README.md) still apply (tooling, determinism, money as `Decimal`, synthetic data only). M1 adds the following.

### Decisions already made

These come from the [M1 decisions](../../epics/m1-ingestion-epics.md#decisions).

| Concern | Choice |
|---|---|
| Storage | PostgreSQL from the start |
| Interface | Command line only; API and screens come later (see the [roadmap](../../../ROADMAP.md#interface-by-milestone)) |
| Holdings detail | Minimum that reconciles to balances: security, quantity, value, asset class |
| Ambiguous dates | A documented per-source rule, plus a flag for a person |

### Tooling additions

| Concern | Choice |
|---|---|
| Database | PostgreSQL 16, run locally with Docker Compose |
| Driver and access | `psycopg` 3 with SQLAlchemy 2 |
| Migrations | Alembic, one linear history |
| Product command line | Typer; console script `onboardkit` (separate from the generator's `onboardkit-gen`) |

### Package layout

```
src/onboardkit/
  datagen/             the generator (M0), unchanged in structure
  db/                  connection settings, engine, migration runner
  model/               the common data model: entity definitions and table layout
  ingest/              file intake (E10, E11)
  standardize/         clean values and building the model (E12)
  lineage/             tracing values and rows (E13)
  cli.py               the product command line; calls into the packages above only
tests/                 mirrors the package layout
docs/data-model.md     the model in business terms (E8-S1)
```

### Cross-cutting rules

- **Logic is separate from the command line.** Anything the command line does is a function in a package; the command only parses arguments and prints. This is what lets a later API call the same code.
- **The pipeline never reads `truth/`.** Ingestion consumes `exports/` only. Only evaluation code (E16) reads the answer key.
- **Tests that need a database** use the marker `db`, run against a throwaway database, and never touch a developer's own data. See E8-S3.
- **Every schema change is a migration.** No table is created or altered outside Alembic.
- **Money** is `Decimal` in code and `NUMERIC` in the database; quantities are `NUMERIC` too. Never floats.

## Story template

Same as M0: header table, user story, context, scope (with out-of-scope), technical design, files to create or change, acceptance criteria as a checklist, test plan, risks and notes.
