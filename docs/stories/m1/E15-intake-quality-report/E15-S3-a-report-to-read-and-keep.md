# E15-S3: A report to read and keep

| Epic | Size | Depends on |
|---|---|---|
| [E15: Intake quality report](../../../epics/m1-ingestion-epics.md#e15-intake-quality-report) | M | E15-S2 |

## User story

As an onboarding analyst, I want to save the report and send it to a colleague who does not use the command line, so that they can read it as it is.

## Context

The epic asks for a report that a non-technical person can read and that can be saved.

## Scope

- `onboardkit report SUBMISSION --firm NAME --out FILE.html`: one self-contained page.
- A short summary first, then files and sources, then what needs attention.
- Plain words for every reason and flag.

**Out of scope:** Excel and client-ready output (M5); branding.

## Technical design

The page is rendered from the same objects as the printed report. It has no scripts and loads nothing from elsewhere. Text from source files is escaped. It holds no clock time or machine path, so the same submission gives the same bytes. An existing file is replaced only with `--overwrite`.

## Files to create or change

`report/`, `cli.py`, tests, `docs/getting-started.md`.

## Acceptance criteria

- [ ] The page opens in a browser with no network and shows every count and item the printed report has.
- [ ] Source text containing markup shows as text.
- [ ] Two runs give identical files.
- [ ] An existing file is left alone without `--overwrite`.

## Test plan

Tests on the rendered page, and a screenshot in the pull request.

## Risks and notes

The page holds client names and account numbers. It goes where the person says and nowhere else.
