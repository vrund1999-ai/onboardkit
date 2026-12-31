# Testing

How tests are organised, what runs where, and which tests keep the documentation honest. All commands run from the repository root.

## Levels

| Level | Purpose | Location | Speed |
|---|---|---|---|
| Unit | One function or class | `tests/datagen/<package>/` | Milliseconds |
| Integration | Stages wired together, `sample` size | `tests/datagen/test_pipeline.py` and similar | Seconds |
| Guard | Documentation, determinism, and repository rules stay true | `tests/guards/`, `tests/datagen/test_determinism.py`, `tests/datagen/test_standard_datasets.py`, `tests/datagen/test_mess_catalogue.py` | Seconds |
| Database | Code that talks to PostgreSQL | `tests/db/`, marked `@pytest.mark.db` | Seconds, needs a server |
| Slow | `default` size datasets and cross-process runs | marked `@pytest.mark.slow` | Seconds to tens of seconds |

CI runs everything on Linux. Windows CI runs everything except the database tests. While iterating, skip the slow tests:

```bash
python -m uv run pytest -m "not slow"
```

Run the whole suite with coverage the way CI does:

```bash
python -m uv run pytest --cov
```

## Markers

| Marker | Meaning |
|---|---|
| `slow` | Takes noticeably long (default-size datasets, separate processes). Declared in `pyproject.toml`; unknown markers are errors (`--strict-markers`). |
| `db` | Needs a PostgreSQL server (`docker compose up -d db`). |

## Database tests

The fixtures in `tests/conftest.py` create a database named `onboardkit_test_<random>` once per session and drop it at the end. `db_connection` runs each test in a transaction that is rolled back, and `database` does the same with the schema in place. They refuse any database whose name does not start with `onboardkit_test_`, so a developer's own data is never touched.

With no reachable server the `db` tests are **skipped** on a developer's machine and **fail** when `CI=true`, so a missing database cannot hide.

## Shared fixtures (`tests/conftest.py`)

| Fixture | Scope | What it gives you |
|---|---|---|
| `sample_dataset` | session | The `typical` preset at `sample` size, seed 42, generated once per run and reused. Do not modify its files; copy them first (`shutil.copytree`). |
| `clean_dataset` | session | The same with the `clean` preset. |
| `tmp_out_root` | function | An empty output root for tests that generate their own datasets. |
| `never_touch_repository_data` | every test (automatic) | Fails any test that creates or removes anything under `data/generated` in the repository. Write to `tmp_path` instead. |

Tests that need a different preset, size, or seed generate their own dataset into `tmp_path`.

## The AI service

Tests and CI never call it. Every test runs with `ONBOARDKIT_AI=replay`, and opening a live client of the service fails the test (`tests/conftest.py`). Answers come from a fake client or a recording; see [what is sent to the AI service](ai-service.md).

## Guard tests

Guards compare what the documents say with what the code does. When one fails, fix whichever side is wrong.

| Guard | Fails when |
|---|---|
| `tests/guards/test_catalogue.py` | A source profile column uses a concept missing from `concepts.yaml`, or a concept is used by no profile (unless listed as intentionally unused in the test). |
| `tests/guards/test_doc_commands.py` | A fenced `bash` or `powershell` block in the README or `docs/` contains an `onboardkit-gen` command the CLI would reject, for example a renamed flag. |
| `tests/guards/test_links.py` | A relative link or heading anchor in a markdown document does not resolve. Links to websites are never followed. |
| `tests/guards/test_story_index.py` | A story file is missing from the story index or the progress table (or the reverse), a status is not in the allowed list, or the done counts and epic roll-ups in `docs/progress/` do not match the rows. |
| `tests/guards/test_versions_and_fixtures.py` | The generator version is not the newest changelog entry, checksums are missing for it, or the coverage threshold is lowered. |
| `tests/datagen/test_mess_catalogue.py` | `docs/mess-catalogue.md` differs from the output of `scripts/mess_catalogue.py`. |
| `tests/datagen/test_standard_datasets.py` | The standard datasets no longer match the recorded checksums (see `docs/datagen-changelog.md` for the procedure). |

A score guard needs the database, so it runs on the Linux CI job only:

| Guard | Fails when |
|---|---|
| `tests/evaluate/test_suggestion_scores.py` | The AI service's recorded answers score differently from [the record](../tests/evaluate/expected/). Skipped until answers are recorded with `scripts/record_ai_answers.py`, which is billed. |
| `tests/evaluate/test_scores.py` | A score of the `clean`, `typical`, `nightmare` or `demo` dataset differs from the recorded one, or [scores.md](scores.md) differs from the record. An improvement fails too. If the change is intended, run `python -m uv run python scripts/update_expected_scores.py` and commit what it rewrites. |

Keep guards simple: they read fenced blocks, headings, and links only. A guard that needs clever parsing will break for the wrong reasons.

## Coverage

`pytest --cov` reports coverage for `src/onboardkit` and fails the run below **85 percent** (`fail_under` in `pyproject.toml`). Raise the number deliberately when coverage allows; never lower it silently. The guard in `tests/guards/test_versions_and_fixtures.py` checks that this page names the same number.

The threshold is enforced on the Linux CI job, which runs the database tests. The Windows job cannot run them (no service containers there), so it reports coverage without failing on it.

## Conventions

- Synthetic data only. Tests must never read or write real client data.
- Tests must not touch the network.
- Determinism: a test that generates data uses a fixed seed and asserts on content, not on the time it ran.
- Name tests after the behavior (`test_a_broken_anchor_is_reported...`), and show a guard failing once by breaking the thing it guards (see the PR that introduced it).
