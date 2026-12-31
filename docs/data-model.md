# Common data model

The single, clean structure every source is converted into. This page describes it in business terms: what each thing is, which facts it holds, and how things relate. How it is stored is a separate matter: the tables are in [`model/tables.py`](../src/onboardkit/model/tables.py), created by the migrations in [`db/migrations/`](../src/onboardkit/db/migrations/versions/0001_initial_model.py). Terms are defined in the [glossary](glossary.md).

All data is synthetic. The examples come from the fictional firm in [fictional-firm.md](fictional-firm.md).

## The model is not the concept catalogue

The [concept catalogue](source-systems.md) describes what each source column means, so answers can be scored. The common model is what the product keeps and what later steps (matching, review, reconciliation, reporting) work on. Every catalogue concept has a place in the model or is explicitly left out; that mapping is kept alongside the model definition and checked by a test.

## Entities at a glance

```
Firm
 +-- Source systems (custodian, CRM, book of business)
 +-- Households
 |     +-- Clients (people)
 +-- Accounts  <---- owned by ---- Clients (many to many)
 |     +-- Balances  (one per source and date)
 |     +-- Holdings  (one per security, source and date)
 +-- Securities
 +-- Source records (where a value came from)
```

| Entity | What it is | Facts it holds |
|---|---|---|
| **Firm** | The advisor firm being onboarded. Everything below belongs to exactly one firm. | Name |
| **Household** | The group of people the firm plans for together. | Name, advisor |
| **Client** | One person the firm serves. | First name, last name, suffix, date of birth, email, phone, address (street, city, state, postal code), last four digits of the tax id, role in the household, client since |
| **Account** | One account at the custodian. | Account number, type, registration title, status, open date, owners |
| **Balance** | What an account was worth on a date, as reported by one source. | Amount, as-of date, source |
| **Security** | Something that can be held, such as a stock or a fund. | Identifier, description, asset class |
| **Holding** | An amount of one security held in one account on a date, as reported by one source. | Quantity, value, as-of date, source |
| **Source record** | The original row a value came from. | Source, file, sheet, row, original text |

## Required and optional facts

Real exports are incomplete, so the model asks for very little and records the rest when it exists.

| Entity | Required | Everything else |
|---|---|---|
| Firm | Name | n/a |
| Household | Name | Advisor |
| Client | Last name | Optional |
| Account | Account number, type | Optional |
| Balance | Amount, as-of date, source | n/a |
| Security | Identifier | Optional |
| Holding | Quantity or value, as-of date, source | Optional |
| Source record | Source, file, row | Sheet (only for workbooks) |

A missing required fact is not hidden. The row is still loaded, and `onboardkit report` lists the gap.

## Relationships

- A **firm** has many households, accounts, securities and source systems. Nothing is shared between firms.
- A **household** has one or more **clients**. A client belongs to one household.
- An **account** has one or more **owners**, and a client can own several accounts. Joint accounts are the common case of many owners.
- An **account** has many **balances** and many **holdings**: one for each source that reports them and each date.
- A **holding** is of one **security**.
- Every stored value can point at a **source record**.

## Rules

1. **The original is kept.** A standardized value is stored next to the text it came from. The model speaks of a value and its original value, so a person can always check what was changed (see [lineage](glossary.md#lineage)).
2. **One fact, many reports.** An account's balance is recorded once per source, because sources disagree and a later milestone reconciles them. The model never overwrites one source's balance with another's.
3. **Source-specific notes stay notes.** Facts only one source has, such as the free-text notes in the book of business or the report date at the top of a custodian file, are kept as labelled notes on the source record. They are not columns of the model.
4. **The model has its own identifiers.** Each source's own key (a custodian account number, a CRM contact id) is kept as an [alias](glossary.md#alias) of the model's entity, so the same thing can be found by any source's name for it.
5. **Differently spelled records are not merged here.** Two rows that look like the same person become two clients until the matching step (M2) decides otherwise.

## Where source columns land

These tables show where the columns of the three simulated sources, including the positions file, go. `-` means the column is kept only as a note on the source record.

### Custodian account master (`custodian_accounts.csv`)

| Column | Lands in |
|---|---|
| `Acct #` | Account: account number |
| `Account Title` | Account: registration title |
| `Acct Type` | Account: type |
| `Status` | Account: status |
| `Open Date` | Account: open date |
| `Market Value`, `Value As Of` | Balance: amount, as-of date |
| `Owner 1`, `Owner 2` | Account: owners (names to be matched to clients) |
| `Mail Addr` | Client: address |
| `TIN Last4` | Client: tax id last four |
| Report date line | - (note) |

### CRM contacts and linked accounts (`crm_contacts.csv`, `crm_linked_accounts.csv`)

| Column | Lands in |
|---|---|
| `contact_id` | Client: alias |
| `first_name`, `last_name`, `suffix` | Client: name |
| `date_of_birth` | Client: date of birth |
| `email`, `phone` | Client: email, phone |
| `street`, `city`, `state`, `zip` | Client: address |
| `household_id`, `household_name` | Household: alias, name |
| `household_role` | Client: role in the household |
| `advisor` | Household: advisor |
| `client_since` | Client: client since |
| `account_number`, `account_type` (linked accounts) | Account: ownership link, account number, type |

### Book of business workbook (`book_of_business.xlsx`)

| Column | Lands in |
|---|---|
| `Household` | Household: name |
| `Advisor` | Household: advisor |
| `AcctNo` | Account: account number |
| `Type` | Account: type |
| `Balance` | Balance: amount (as-of date is the file's date) |
| `Notes` | - (note) |
| `Last Review` | - (note) |

### Custodian positions (`custodian_positions.csv`)

| Column | Lands in |
|---|---|
| `Acct #` | Holding: account |
| `Symbol`, `Security Description`, `Asset Class` | Security: identifier, description, asset class |
| `Quantity`, `Market Value` | Holding: quantity, value |
| `Price`, `Price Date` | Holding: as-of date (price is a note) |

## How the model is filled

`onboardkit standardize` fills the model from the clean values of one submission. Only exact keys connect rows; nothing is matched by name (that is M2).

| Entity | Created from | Key |
|---|---|---|
| Household, client | CRM contacts | household id, contact id |
| Account | Custodian files, CRM linked accounts, book of business | account number |
| Ownership | CRM linked accounts | contact id and account number |
| Balance | Custodian and book of business, one each | account and source |
| Security, holding | Custodian positions | symbol; account and security |

When sources disagree about an account's type, status or open date, the custodian wins, then the CRM, then the book. Balances are never merged. Household names in the book and owner names at the custodian create nothing yet; they stay on their source records. Building replaces the firm's model with that of the submission being built. Rows that create nothing, or lose part of what they say, are counted and listed with `--show-flags`.

Every stored fact has at least one origin in `value_origin`: the source record (file, sheet, row), the column header and the original text, which together name one cell. A balance date taken from the report date line above the header has no column; its text is part of a cell of that line. A value filled down from a row above is traced to the row it is written on. Where another source also states a fact that was taken from the first, its cell is kept as an origin marked not chosen. `onboardkit trace value` lists both. The first row with a key wins: a later row from the same source that disagrees with it, or adds nothing, is left out, and keeps a link to the first; one that only fills in what the first left empty is used. A data row the build could not fully use keeps the reason, and `onboardkit trace row` shows it with what the row became.

## Submissions

Intake records what arrived before anything is interpreted. A **submission** belongs to one firm; each of its files has a source (recognized from its header cells, or stated by the person) and an outcome.

Two tables record suggestions and decisions and are not part of the model itself: `ai_exchange` (every request to the AI service and its answer), `column_mapping` (what the columns of an unfamiliar file were proposed or approved to mean; approved rows are also offered to other firms' files with the same headers), `match_suggestion` (what the service said about an uncertain pair), `match_decision` (what a person said about two mentions), `firm_setting` (the firm's thresholds), `decision_log` (who decided what, when and why; only ever added to) and `threshold_merge` (the pairs the last build applied because of one).

## Where concepts land

Every concept in the [concept catalogue](source-systems.md) has exactly one row here. The table is generated from `src/onboardkit/model/concept_map.yaml`.

<!-- concept-map:start -->
| Concept | Entity | Fact |
|---|---|---|
| `household.name` | Household | name |
| `household.source_id` | Household | alias |
| `household.advisor` | Household | advisor |
| `person.source_id` | Client | alias |
| `person.first_name` | Client | first name |
| `person.last_name` | Client | last name |
| `person.suffix` | Client | suffix |
| `person.date_of_birth` | Client | date of birth |
| `person.tax_id_last4` | Client | tax id last4 |
| `person.email` | Client | email |
| `person.phone` | Client | phone |
| `person.address_line1` | Client | address street |
| `person.address_city` | Client | address city |
| `person.address_state` | Client | address state |
| `person.address_postal` | Client | address postal code |
| `person.household_role` | Client | household role |
| `person.client_since` | Client | client since |
| `account.number` | Account | account number |
| `account.type` | Account | type |
| `account.registration` | Account | registration title |
| `account.status` | Account | status |
| `account.open_date` | Account | open date |
| `account.balance` | Balance | amount |
| `account.balance_as_of` | Balance | as of date |
| `account.owner_names` | Account | owners |
| `meta.notes` | Source record | note |
| `meta.review_date` | Not carried over | An internal review date of one source, not a fact of the model; it stays in the original row on the source record. |
| `holding.account_number` | Holding | account |
| `holding.security_symbol` | Security | identifier |
| `holding.security_name` | Security | description |
| `holding.asset_class` | Security | asset class |
| `holding.quantity` | Holding | quantity |
| `holding.price` | Not carried over | The model keeps quantity and value, not prices; the price stays in the original row on the source record. |
| `holding.value` | Holding | value |
| `holding.as_of` | Holding | as of date |
<!-- concept-map:end -->

## Later enhancements

Not in the first version of the model, by decision: prices over time, cost basis and tax lots, transactions, income, and richer holdings detail.
