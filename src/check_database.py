
import duckdb
import pandas as pd

con = duckdb.connect(
    "data/civicpulse_v2.duckdb",
    read_only=True
)

print("\nTABLE COUNTS")

for table in [
    "fact_tickets",
    "ticket_source_rows",
    "rejected_rows",
    "data_quality_flags",
    "ingestion_run_log"
]:
    count = con.execute(
        f"SELECT COUNT(*) FROM {table}"
    ).fetchone()[0]
    print(f"{table}: {count}")

print("\nFACT TICKETS COLUMNS")
print(con.execute("DESCRIBE fact_tickets").df())

print("\nSOURCE FILE SUMMARY")
print(con.execute("""
SELECT SOURCE_FILE, COUNT(*) AS total_rows
FROM fact_tickets
GROUP BY SOURCE_FILE
""").df())

print("\nPLAN SUMMARY")
print(con.execute("""
SELECT PLAN_STANDARDIZED, COUNT(*) AS total_rows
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

print("\nLATEST INGESTION RUN")
print(con.execute("""
SELECT *
FROM ingestion_run_log
ORDER BY run_started_at DESC
LIMIT 1
""").df())

df = pd.read_parquet(
    "data/processed/november_2025.parquet"
)

print("\nLATEST PARQUET PLAN SUMMARY")
print(df["PLAN_STANDARDIZED"].value_counts(dropna=False))

print("\nDATABASE PLAN SUMMARY")
print(con.execute("""
SELECT
    PLAN_STANDARDIZED,
    COUNT(*) AS total_rows
FROM fact_tickets
WHERE SOURCE_FILE = 'TB_tickets_2025_11.csv'
GROUP BY PLAN_STANDARDIZED
ORDER BY total_rows DESC
""").fetchdf())

con.close()

print("\nDATABASE VERIFICATION COMPLETED")
