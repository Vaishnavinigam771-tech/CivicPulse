
import duckdb
import pandas as pd

con = duckdb.connect("data/civicpulse_v3.duckdb")

print("\nTABLE COUNT")
print(con.execute("""
SELECT COUNT(*) AS total_rows
FROM fact_tickets
""").df())

print("\nTABLE COLUMNS")
print(con.execute("""
DESCRIBE fact_tickets
""").df())

print("\nSOURCE FILE SUMMARY")
print(con.execute("""
SELECT
    SOURCE_FILE,
    COUNT(*) AS total_rows
FROM fact_tickets
GROUP BY SOURCE_FILE
ORDER BY SOURCE_FILE
""").df())

print("\nPLAN SUMMARY")
print(con.execute("""
SELECT
    PLAN_STANDARDIZED,
    COUNT(*) AS total_rows
FROM fact_tickets
GROUP BY PLAN_STANDARDIZED
ORDER BY total_rows DESC
""").df())

print("\nCUSTOMER ID CHECK")
print(con.execute("""
SELECT
    COUNT(*) AS total_rows,
    COUNT(CUST_ID) AS available_customer_ids,
    COUNT(*) - COUNT(CUST_ID) AS missing_customer_ids
FROM fact_tickets
""").df())

print("\nDISPOSITION SUMMARY")
print(con.execute("""
SELECT
    DISPOSITION,
    COUNT(*) AS total_rows
FROM fact_tickets
GROUP BY DISPOSITION
ORDER BY total_rows DESC
""").df())

print("\nANALYSIS ELIGIBILITY")
print(con.execute("""
SELECT
    IS_ANALYSIS_ELIGIBLE,
    COUNT(*) AS total_rows
FROM fact_tickets
GROUP BY IS_ANALYSIS_ELIGIBLE
ORDER BY IS_ANALYSIS_ELIGIBLE
""").df())

print("\nREPEAT ELIGIBILITY")
print(con.execute("""
SELECT
    IS_REPEAT_ELIGIBLE,
    COUNT(*) AS total_rows
FROM fact_tickets
GROUP BY IS_REPEAT_ELIGIBLE
ORDER BY IS_REPEAT_ELIGIBLE
""").df())

print("\nSLA ELIGIBILITY")
print(con.execute("""
SELECT
    IS_SLA_ELIGIBLE,
    COUNT(*) AS total_rows
FROM fact_tickets
GROUP BY IS_SLA_ELIGIBLE
ORDER BY IS_SLA_ELIGIBLE
""").df())

df = pd.read_parquet(
    "data/processed/november_2025.parquet"
)

print("\nLATEST PARQUET PLAN SUMMARY")
print(
    df["PLAN_STANDARDIZED"].value_counts(dropna=False)
)

print("\nDATABASE PLAN SUMMARY FOR NOVEMBER")
db_plan = con.execute("""
SELECT
    PLAN_STANDARDIZED,
    COUNT(*) AS total_rows
FROM fact_tickets
WHERE SOURCE_FILE = 'TB_tickets_2025_11.csv'
GROUP BY PLAN_STANDARDIZED
ORDER BY PLAN_STANDARDIZED
""").fetchdf()

print(db_plan)

print("\nPARQUET AND DATABASE ROW COUNT")

parquet_count = len(df)

database_count = con.execute("""
SELECT COUNT(*)
FROM fact_tickets
WHERE SOURCE_FILE = 'TB_tickets_2025_11.csv'
""").fetchone()[0]

print("Parquet:", parquet_count)
print("Database:", database_count)

print("\nROW COUNT MATCH")
print(parquet_count == database_count)

print("\nINGESTION RUN LOG")

run_log_columns = con.execute("""
DESCRIBE ingestion_run_log
""").df()["column_name"].str.lower().tolist()

print("Run log columns:")
print(run_log_columns)

required_columns = [
    "ingestion_run_id",
    "source_file",
    "rows_read",
    "rows_loaded",
    "rows_set_aside",
    "rows_duplicate_suppressed",
    "rows_quarantined",
    "rows_business_excluded",
    "run_status",
    "run_completed_at",
    "processing_seconds"
]

missing_columns = [
    column for column in required_columns
    if column not in run_log_columns
]

if not missing_columns:

    print("\nLATEST NOVEMBER INGESTION RUNS")

    run_log = con.execute("""
    SELECT
        ingestion_run_id,
        source_file,
        rows_read,
        rows_loaded,
        rows_set_aside,
        rows_duplicate_suppressed,
        rows_quarantined,
        rows_business_excluded,
        run_status,
        run_completed_at,
        processing_seconds
    FROM ingestion_run_log
    WHERE source_file = 'TB_tickets_2025_11.csv'
    ORDER BY run_completed_at DESC
    LIMIT 5
    """).df()

    print(run_log)

    print("\nRUN LOG RECONCILIATION")

    reconciliation = con.execute("""
    SELECT
        ingestion_run_id,
        source_file,
        rows_read,
        rows_loaded,
        rows_set_aside,
        rows_read = rows_loaded + rows_set_aside
            AS reconciliation_passed
    FROM ingestion_run_log
    WHERE source_file = 'TB_tickets_2025_11.csv'
    ORDER BY run_completed_at DESC
    LIMIT 5
    """).df()

    print(reconciliation)

    if not reconciliation.empty:
        print("\nLATEST RUN RECONCILIATION STATUS")
        print(reconciliation.iloc[0]["reconciliation_passed"])

else:
    print("\nMISSING RUN LOG COLUMNS")
    print(missing_columns)

    print("\nAVAILABLE RUN LOG DATA")
    print(con.execute("""
    SELECT *
    FROM ingestion_run_log
    ORDER BY run_completed_at DESC
    LIMIT 5
    """).df())

print("\nFINAL DATABASE CHECKS")

print("Parquet and Database Match:", parquet_count == database_count)

if not missing_columns and not reconciliation.empty:
    print(
        "Run Log Reconciliation:",
        bool(reconciliation.iloc[0]["reconciliation_passed"])
    )

print("\nDATABASE VERIFICATION COMPLETED")

con.close()
