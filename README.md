# CivicPulse

### Data Foundation and Service Analytics for Tarang Broadband

A reproducible data pipeline and dashboard that shows whether a broadband provider is closing **tickets** or fixing **faults**.

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![DuckDB](https://img.shields.io/badge/DuckDB-storage-FFF000?logo=duckdb&logoColor=black)
![Streamlit](https://img.shields.io/badge/Streamlit-dashboard-FF4B4B?logo=streamlit&logoColor=white)
![Tests](https://img.shields.io/badge/tests-pytest-0A9EDC?logo=pytest&logoColor=white)


## Table of contents

1. [Overview](#1-overview)
2. [Key features](#2-key-features)
3. [Architecture](#3-architecture)
4. [Repository structure](#4-repository-structure)
5. [Getting started](#5-getting-started)
6. [Usage](#6-usage)
7. [Data quality and business rules](#7-data-quality-and-business-rules)
8. [Database design](#8-database-design)
9. [Dashboard and access control](#9-dashboard-and-access-control)
10. [NOC outage log](#10-noc-outage-log)
11. [Testing](#11-testing)
12. [Data protection](#12-data-protection)
13. [Project status and open items](#13-project-status-and-open-items)
14. [Contributing](#14-contributing)

## 1. Overview

**Client:** Tarang Broadband Private Limited, Kochi (about 92,000 home and small-business connections, 22 area teams).
**Delivered by:** LogicVeda Technologies project team, CivicPulse Release 1.0.

Tarang Broadband's resolution times look excellent, yet customers keep complaining. In the words of the client's Head of Customer Experience:
*"I think we close tickets, not faults."* CivicPulse proves or disproves this with evidence. It loads twelve months of help-desk
tickets (November 2025 to October 2026), checks every row, links repeat complaints, and answers the client's budget question:

> Which areas and issue types produce the most repeat complaints, and how many technician visits a month would be saved
> if the worst five areas matched the average?

## 2. Key features

- **Full accountability of data:** every row read is either loaded, excluded by a business rule, or quarantined with a reason code. Rows read always equal rows loaded plus rows set aside.
- **Safe re-runs:** loading the same month twice leaves row counts unchanged, proven by an automated test.
- **Validation and standardisation:** dates in several formats, issue names, areas, plans and statuses are standardised by documented rules. Raw files are never modified.
- **Repeat-complaint analysis:** same customer, same issue group, within 7 days.
- **Dashboard:** date, category, issue and area filters, a ranked table of areas, and daily volume and backlog trends, with a login and per-area access.
- **Outage-aware measures:** every measure can be shown with and without tickets created during an NOC area-wide outage.
- **Privacy by design:** names and phone numbers are never stored or shown.

## 3. Architecture

```mermaid
flowchart LR
    A[Raw monthly CSVs<br/>zip, never committed] --> B[load_month_data.py<br/>read and clean]
    B --> C[check_rows.py<br/>validate and classify rows]
    C --> D[(DuckDB<br/>fact, dim, audit tables)]
    D --> E[export_dashboard_data.py<br/>totals only]
    O[NOC outage log<br/>area, start, end] --> E
    E --> F[ticket_summary.csv]
    F --> G[app.py<br/>Streamlit dashboard]
```

| Layer | Responsibility |
|---|---|
| Ingestion | Reads the month file, converts time zones, standardises issue, area, plan and status values |
| Validation | Classifies every row: loaded, duplicate suppressed, quarantined or business-excluded |
| Storage | DuckDB tables for accepted tickets, source-row traceability, rejected rows, quality flags and the run log |
| Export | Aggregates to totals by date, area, issue group, issue and outage flag (no personal data) |
| Presentation | Streamlit dashboard with login and filters |

## 4. Repository structure

```text
CivicPulse/
├── app.py                          # Streamlit dashboard
├── run_pipeline.py                 # Pipeline entry point
├── requirements.txt
├── users.json                      # Dashboard users (hashed passwords)
├── dashboard_data/
│   └── ticket_summary.csv          # Dashboard data (totals only)
├── docs/
│   └── design.md                   # Database and validation design
├── src/
│   ├── eda/
│   │   ├── load_month_data.py      # Read and clean a month file
│   │   └── check_rows.py           # Validate rows and load DuckDB
│   ├── export_dashboard_data.py    # Build dashboard data
│   ├── outage.py                   # Outage window flagging
│   └── auth.py                     # Dashboard login
├── tests/
│   ├── test_repeat_load.py         # Same month twice: counts unchanged
│   └── test_outage.py              # Outage rules
└── data/                           # Local only, git-ignored (raw files, DuckDB)
```

## 5. Getting started

**Prerequisites:** Python 3.12 and Git.

```powershell
# 1. Create and activate a virtual environment
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Install dependencies
pip install -r requirements.txt
```

**3. Add the raw data.** Run the pipeline and select one or more raw CSV or ZIP files in the file popup. Raw files are git-ignored and must never be committed.

## 6. Usage

| Task | Command |
|---|---|
| Load and validate data into DuckDB | `python run_pipeline.py` (select CSV/ZIP files in the popup) |
| Rebuild the dashboard data | `python -m src.export_dashboard_data` |
| Start the dashboard | `streamlit run app.py` |
| Run all tests | `pytest -v` |
| Run the repeat-load test | `pytest tests/test_repeat_load.py -v -s` |

The database is written to `data/civicpulse_v3.duckdb`. Re-run `python -m src.export_dashboard_data` after loading more months.

## 7. Data quality and business rules

Agreed with the client unless marked *assumption*.

| Area | Rule |
|---|---|
| Row accounting | Rows read = loaded + set aside, for every file |
| Test data | Rows marked TEST are not tickets and are set aside |
| Scope | Installation and billing tickets are not faults and are excluded from every measure |
| Duplicates | One row per ticket ID is kept; other rows are suppressed and traceable to the source row |
| Bad rows | Invalid rows (for example closed before created) are quarantined with a reason code, never corrected silently |
| October 2026 file | Exported in UTC; 5 hours 30 minutes are added to its times |
| Missing area | Reported as `UNALLOCATED`, never dropped |
| Areas | Names are kept as in the ticket files. Alwaye and Aluva, and Kakkanad East and KKD, are separate areas |
| Plans | HOME variants use home limits, BIZ and Business use business limits. A blank plan is "plan unknown" with no limit assumed |
| Customer ID | Tickets without a customer ID are excluded from repeat measures but kept in volume and backlog |
| Month | A ticket belongs to the month it was created |
| Repeat complaint | Same customer, same issue group, within 7 days of the earlier ticket's creation |
| Issue groups | `CONNECTIVITY` (no internet, link down, ONT fault, frequent disconnection) and `SPEED_WIFI` (slow speed, Wi-Fi) |
| Time allowed | Clock starts at creation and runs 24 hours a day; it stops at RESOLVED |
| First-time resolution | Share of resolved tickets not followed by a repeat; a month is provisional until the 7th of the next month |
| Percentages | Shown to one decimal place |
| Visits | An estimate only: client working figures are 85% of repeat tickets and 55% of first-time fault tickets need a visit |

## 8. Database design

| Table | Purpose |
|---|---|
| `fact_tickets` | Accepted canonical tickets (47 columns) with standardised values and flags |
| `ticket_source_rows` | Every source row with its disposition, hash and duplicate group |
| `rejected_rows` | Quarantined rows with reason codes |
| `data_quality_flags` | Non-blocking quality flags per source row |
| `ingestion_run_log` | One entry per run: rows read, loaded, suppressed, quarantined, excluded, status, timings |
| `fact_daily_ticket_metrics` | Daily ticket measures |
| `dim_area`, `dim_category`, `dim_calendar` | Dimension tables |

Each load deletes that source file's rows and re-inserts them inside one transaction, which makes repeated loads safe.
See [`docs/design.md`](docs/design.md) for the full design.

## 9. Dashboard and access control

The dashboard offers:

- Filters for **date**, **category** (issue group), **issue type** and **area**.
- Key figures: tickets opened, share meeting the time allowed, and open tickets at the end of the range.
- A **ranked table of areas** and **trends** for daily tickets and open backlog.
- A with / without comparison for outage tickets.

**Access.** A login is required, and the dashboard must not be open to anyone with the link. Area leads see only their own area; head office sees all areas.
The dashboard reads totals only and shows no names, phone numbers, customer IDs or ticket IDs.

| User | Access | Note |
|---|---|---|
| `reviewer` | All areas | Demo account, password `Reviewer#2026`; change before real use |
| `cherthala_lead` | Cherthala only | Demo account, password `Cherthala#2026`; change before real use |

To add a user: `python -m src.auth NAME PASSWORD AREA`, then add the printed entry to `users.json`, or set it as the `CIVICPULSE_USERS` secret on the host.

**Deployment.** Streamlit Community Cloud: connect this repository and set the main file to `app.py`.

## 10. NOC outage log

Area-wide outages are not the area team's fault, so tickets created during an outage can be separated.

- A ticket is an **outage ticket** only if it was created **inside the NOC window for its area, start to end inclusive**.
- A ticket created after the outage ends is not an outage ticket. Repeat chains are judged ticket by ticket.
- *With all tickets = without outage tickets + outage tickets.*

```powershell
python -m src.export_dashboard_data --outage-log outage_log.csv --log-tz IST
```

The log is a CSV with columns `area,start,end`, with area names exactly as in the ticket files. Use `--log-tz UTC` if the NOC exports in UTC.
The export prints how many tickets fall in each window and warns about unknown area names or empty windows, which usually mean a spelling or time zone mismatch.

## 11. Testing

```powershell
pytest -v
```

| Test | What it proves |
|---|---|
| `test_repeat_load.py` | Running the pipeline twice on the same month leaves all row counts unchanged, and rows read equal loaded plus set aside |
| `test_outage.py` | Window boundaries are inclusive, other areas and times are not flagged, UTC logs are converted, bad logs are rejected, with = without + outage |

The repeat-load test is skipped when the raw zip is not present in `data/raw/`.

## 12. Data protection

- Names and phone numbers must never appear in the dashboard, reports, logs, screenshots or this repository.
- Do **not** commit `data/raw/` or `data/*.duckdb`. They hold raw files and customer IDs.
- `dashboard_data/ticket_summary.csv` contains totals only and is safe to commit.

## 13. Project status and open items

**Done:** design document, ingestion and validation pipeline, DuckDB storage with audit tables, repeat-load test, dashboard with login, outage flagging.

**In progress:** loading all twelve months (the dashboard shows only the months loaded), updating the Dockerfile to include `src/`.

**Waiting on the client:**

- NOC outage log (target: before noon on Wednesday 23 December 2026).
- The system's auto-closure rule. Close times are used as given and are **unconfirmed** until then.
- Whether about 3,000 old open tickets are live or stale. They are shown as open and labelled **unconfirmed**.
- The old-to-new issue name mapping for tickets before February 2026.
- Whether `EDAPALLY` and `EDAPPALLY` are the same area, the weekly report start day, and the named dashboard users.

## 14. Contributing

- One repository. All changes go through **pull requests reviewed by a teammate**.
- Each person commits their own work from their own GitHub account, in small, clear commits.
- Create a branch, for example `yourname/short-description`, and open a pull request when the tests pass.
- Do not overwrite a teammate's files without discussing it.
- Keep assumptions and decisions in `docs/`.


Built by the LogicVeda project team for Tarang Broadband Private Limited. Release 1.0.

</div>
Run pipeline: `python run_pipeline.py`


## Roles


The roles are :

1) loader - Vaishnavi Nigam
2) checks - Venkaatesh M
3) warehouse - Yaman Chowdhary
4) measures - Yaman Chowdhary
5) dashboard - Allaishah 
6) report - Allaishah
