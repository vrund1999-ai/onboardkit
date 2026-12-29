# What is sent to the AI service

onboardkit asks the Claude API for two things: what the columns of an unfamiliar file mean, and whether two records are the same person or household. This page is the rule for what goes into those requests. No request is made yet: the rule comes first (E18-S1).

All data in this project is synthetic. The rule is written as a real firm would need it.

## For a column

- Its header and its position.
- At most five sample values, each cut to 80 characters.
- **Every digit in a sample is sent as `9`.** `MC143753` is sent as `MC999999`, and `12/31/2025` as `99/99/9999`. The shape shows what a column is; the value is not needed.
- A header keeps short numbers (`Owner 1`). Runs of four or more digits are masked, in case a data row is mistaken for the header.

## For a possible match

- Names, household names, email, street, city and state, as each record states them, with digits masked.
- For date of birth, phone, tax id, postal code, account and household: only whether they are `same`, `different` or `missing`. The values are compared in code and never sent.

## Never sent

Tax id digits, account numbers, dates and amounts. Also file names, sheet names and whole rows.

## What this does not hide

Names, email addresses and street names in words are sent as they are, including any that stand in a notes column. A firm with real clients would have to accept that, or ask for a stricter rule.

## How it is enforced

Requests are built only from the types in [`assist/payload.py`](../src/onboardkit/assist/payload.py), which refuse an unmasked digit. No other package may import the service's SDK, and a test checks it.
