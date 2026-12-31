# Week 4 – Privacy Audit and Clean Rebuild

## 1. Privacy Audit

Searched repository source files, generated outputs, database schemas, and dashboard data for direct personal fields, including:

- Customer names
- Phone numbers and mobile numbers
- Email addresses
- Residential addresses
- First names and last names

No direct personal fields were found in the audited generated outputs, database schemas, or dashboard data.

`CUST_ID` is retained internally for repeat-complaint analysis and is treated as pseudonymous internal data. Raw source files may contain personal information and remain restricted to the raw-data area.

## 2. Clean Rebuild

Executed:

`python src/rebuild_all_months.py`

The rebuild was tested using the portable project input directory:

- `data/rebuild_inputs/processed`
- `data/rebuild_inputs/audit`

The test database was:

`data/civicpulse_week4_portable_test.duckdb`

The test database was deleted and rebuilt successfully using the same single command. All 12 monthly files were processed, and all five SQL steps completed without errors.

## 3. Reconciliation Results

| Metric | Count |
|---|---:|
| Source rows read | 34,760 |
| Canonical tickets loaded | 29,557 |
| Duplicate rows suppressed | 235 |
| Quarantined rows | 1,532 |
| Business-excluded rows | 3,436 |
| Ingestion runs | 12 |

Reconciliation:

`29,557 + 235 + 1,532 + 3,436 = 34,760`

Additional checks:

- Fact tickets: 29,557 rows.
- Unique ticket IDs: 29,557.
- Null ticket IDs: 0.
- All nine expected database tables were created.
- All five SQL scripts executed successfully.

## 4. Result

Privacy audit and clean rebuild checks passed.

The rebuild used project-relative input paths and a separate test database. Existing V2, V3, and backup databases were not overwritten.