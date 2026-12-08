
import zipfile
import pandas as pd

zip_path = "data/raw/TB_tickets_Nov25_Oct26.zip"
csv_name = "TB_tickets_2025_11.csv"

with zipfile.ZipFile(zip_path, "r") as z:
    with z.open(csv_name) as file:
        df = pd.read_csv(file)

print("Total rows:", len(df))

print("\nRequired Field Checks:")
print("Missing TICKET_ID:", df["TICKET_ID"].isna().sum())
print("Missing CREATED:", df["CREATED"].isna().sum())
print("Missing ISSUE:", df["ISSUE"].isna().sum())
print("Missing STATE:", df["STATE"].isna().sum())

print("\nOptional Field Checks:")
print("Missing CLOSED:", df["CLOSED"].isna().sum())
print("Missing AREA:", df["AREA"].isna().sum())
print("Missing CUST_ID:", df["CUST_ID"].isna().sum())
print("Missing PLAN:", df["PLAN"].isna().sum())

print("\nDuplicate Ticket ID Check:")
print("Duplicate rows:", df["TICKET_ID"].duplicated(keep=False).sum())
print("Unique duplicate IDs:", df.loc[
    df["TICKET_ID"].duplicated(keep=False), "TICKET_ID"
].nunique())

print("\nISSUE Categories:")
print(df["ISSUE"].value_counts(dropna=False).to_string())

print("\nSTATE Categories:")
print(df["STATE"].value_counts(dropna=False).to_string())

print("\nVIA Categories:")
print(df["VIA"].value_counts(dropna=False).to_string())

df["ISSUE_NORMALIZED"] = df["ISSUE"].astype("string").str.strip().str.upper()

df["STATE_NORMALIZED"] = df["STATE"].astype("string").str.strip().str.upper()

df["VIA_NORMALIZED"] = df["VIA"].astype("string").str.strip().str.upper()

print("\nNormalized ISSUE Categories:")
print(df["ISSUE_NORMALIZED"].value_counts(dropna=False).to_string())

print("\nNormalized STATE Categories:")
print(df["STATE_NORMALIZED"].value_counts(dropna=False).to_string())

print("\nNormalized VIA Categories:")
print(df["VIA_NORMALIZED"].value_counts(dropna=False).to_string())

print("\nISSUE COUNT RECONCILIATION:")
print("Total DataFrame rows:", len(df))
print("Total ISSUE values:", df["ISSUE_NORMALIZED"].value_counts(dropna=False).sum())
print("Missing ISSUE values:", df["ISSUE_NORMALIZED"].isna().sum())

issue_mapping = {
    "SLOW SPEED": "SPEED",
    "LOW SPEED": "SPEED",
    "SPEED ISSUE": "SPEED",
    "LINK DOWN": "CONNECTIVITY",
    "LOS / LINK DOWN": "CONNECTIVITY",
    "INTERNET DOWN": "CONNECTIVITY",
    "NO INTERNET": "CONNECTIVITY",
    "NO CONNECTIVITY": "CONNECTIVITY",
    "FREQUENT DISCONNECTION": "CONNECTIVITY",
    "WIFI ISSUE": "WIFI",
    "ONT FAULT": "ONT",
    "INSTALLATION": "INSTALLATION",
    "BILLING": "BILLING",
    "TEST": "REVIEW"
}

df["ISSUE_GROUP"] = df["ISSUE_NORMALIZED"].map(issue_mapping)

print("\nISSUE GROUP SUMMARY:")
print(df["ISSUE_GROUP"].value_counts(dropna=False).to_string())

print("\nUnmapped ISSUE Categories:")
print(df.loc[df["ISSUE_GROUP"].isna(), "ISSUE_NORMALIZED"].value_counts().to_string())
df["ANALYSIS_ELIGIBLE"] = ~df["ISSUE_GROUP"].isin(["INSTALLATION", "BILLING"])

print("\nAnalysis Eligibility:")
print(df["ANALYSIS_ELIGIBLE"].value_counts().to_string())
df["IS_RESOLVED"] = df["STATE_NORMALIZED"].isin(["CLOSED", "RESOLVED"])

print("\nResolution Status:")
print(df["IS_RESOLVED"].value_counts().to_string())

print("\nState-wise Ticket Count:")
print(df["STATE_NORMALIZED"].value_counts().to_string())
def parse_dates(series):
    values = series.astype("string").str.strip()
    result = pd.Series(pd.NaT, index=series.index, dtype="datetime64[ns]")

    formats = [
        "%d-%m-%Y %H:%M",
        "%Y-%m-%dT%H:%M:%S",
        "%d/%m/%y %I:%M %p"
    ]

    for fmt in formats:
        mask = result.isna() & values.notna() & values.ne("")
        parsed = pd.to_datetime(values.loc[mask], format=fmt, errors="coerce")
        result.loc[mask] = parsed

    return result


created_dates = parse_dates(df["CREATED"])
closed_dates = parse_dates(df["CLOSED"])

df["CREATED_DATE"] = created_dates
df["CLOSED_DATE"] = closed_dates

df["RESOLUTION_HOURS"] = (
    df["CLOSED_DATE"] - df["CREATED_DATE"]
).dt.total_seconds() / 3600

resolved_tickets = df[
    df["IS_RESOLVED"] & df["CLOSED_DATE"].notna()
]

print("\nResolution Time Summary:")
print(resolved_tickets["RESOLUTION_HOURS"].describe())
negative_resolution = resolved_tickets[
    resolved_tickets["RESOLUTION_HOURS"] < 0
]

zero_resolution = resolved_tickets[
    resolved_tickets["RESOLUTION_HOURS"] == 0
]

print("\nResolution Time Validation:")
print("Negative resolution times:", len(negative_resolution))
print("Zero resolution times:", len(zero_resolution))
print("Valid positive resolution times:", (resolved_tickets["RESOLUTION_HOURS"] > 0).sum())
print("\nNegative Resolution Records:")

print(
    negative_resolution[
        [
            "CREATED_DATE",
            "CLOSED_DATE",
            "ISSUE_GROUP",
            "STATE_NORMALIZED",
            "RESOLUTION_HOURS"
        ]
    ].head(10).to_string(index=False)
)
print("\nNegative Records by Issue Group:")
print(
    negative_resolution["ISSUE_GROUP"]
    .value_counts(dropna=False)
    .to_string()
)

print("\nNegative Records by Analysis Eligibility:")
print(
    negative_resolution["ANALYSIS_ELIGIBLE"]
    .value_counts(dropna=False)
    .to_string()
)
df["QUARANTINE_REASON"] = pd.NA

df.loc[
    df["RESOLUTION_HOURS"] < 0,
    "QUARANTINE_REASON"
] = "NEGATIVE_RESOLUTION_TIME"

print("\nQuarantine Reason Summary:")
print(df["QUARANTINE_REASON"].value_counts(dropna=False).to_string())
df["IS_VALID_FOR_ANALYSIS"] = (
    df["ANALYSIS_ELIGIBLE"] &
    df["QUARANTINE_REASON"].isna()
)

print("\nFinal Analysis Validation:")
print(df["IS_VALID_FOR_ANALYSIS"].value_counts().to_string())

print("\nReconciliation:")
print("Total rows:", len(df))
print("Valid rows:", df["IS_VALID_FOR_ANALYSIS"].sum())
print("Quarantined rows:", df["QUARANTINE_REASON"].notna().sum())
print("\nDetailed Reconciliation:")
print("Total rows:", len(df))
print("Business excluded:", (~df["ANALYSIS_ELIGIBLE"]).sum())
print("Quarantined:", df["QUARANTINE_REASON"].notna().sum())
print("Valid for analysis:", df["IS_VALID_FOR_ANALYSIS"].sum())
print(
    "Not valid for analysis:",
    (~df["IS_VALID_FOR_ANALYSIS"]).sum()
)
business_cols = [
    "CREATED",
    "CLOSED",
    "ISSUE_NORMALIZED",
    "AREA",
    "STATE_NORMALIZED",
    "VIA_NORMALIZED",
    "PLAN"
]

duplicates = df[df.duplicated("TICKET_ID", keep=False)]

duplicate_summary = duplicates.groupby("TICKET_ID").agg(
    row_count=("TICKET_ID", "size"),
    **{
        f"{col}_versions": (col, "nunique")
        for col in business_cols
    }
)

duplicate_summary["HAS_CONFLICT"] = duplicate_summary[
    [f"{col}_versions" for col in business_cols]
].gt(1).any(axis=1)

print("\nDuplicate Investigation Summary:")
print("Total duplicate IDs:", len(duplicate_summary))
print("IDs with conflicts:", duplicate_summary["HAS_CONFLICT"].sum())
print("IDs without conflicts:", (~duplicate_summary["HAS_CONFLICT"]).sum())
quarantine_df = df[
    df["QUARANTINE_REASON"].notna()
].copy()

print("\nQuarantine Summary:")
print("Total quarantined rows:", len(quarantine_df))
print(quarantine_df["QUARANTINE_REASON"].value_counts().to_string())


quarantine_output_df = quarantine_df.drop(
    columns=["CUST_NAME", "PHONE", "CUST_ID"],
    errors="ignore"
)

quarantine_output_df.to_csv(
    "data/quarantine/november_2025_quarantine.csv",
    index=False
)

print("\nPrivacy-safe quarantine file saved successfully.")
processed_df = df[
    df["IS_VALID_FOR_ANALYSIS"]
].copy()

processed_df = processed_df.drop(
    columns=["CUST_NAME", "PHONE", "CUST_ID"],
    errors="ignore"
)

print("\nProcessed Data Summary:")
print("Rows ready to load:", len(processed_df))
print("Columns:", processed_df.columns.tolist())
processed_df.to_parquet(
    "data/processed/november_2025.parquet",
    index=False
)

print("\nProcessed Parquet file saved successfully.")
import duckdb
import time

load_start = time.perf_counter()

con = duckdb.connect("data/civicpulse.duckdb")

con.execute("""
CREATE TABLE IF NOT EXISTS tickets AS
SELECT *, 'TB_tickets_2025_11.csv' AS SOURCE_FILE
FROM read_parquet('data/processed/november_2025.parquet')
WHERE 1 = 0
""")

con.execute("""
DELETE FROM tickets
WHERE SOURCE_FILE = 'TB_tickets_2025_11.csv'
""")

con.execute("""
INSERT INTO tickets
SELECT *, 'TB_tickets_2025_11.csv' AS SOURCE_FILE
FROM read_parquet('data/processed/november_2025.parquet')
""")

rows_read = len(df)
rows_loaded = con.execute("""
SELECT COUNT(*)
FROM tickets
WHERE SOURCE_FILE = 'TB_tickets_2025_11.csv'
""").fetchone()[0]

rows_set_aside = rows_read - rows_loaded

load_time = time.perf_counter() - load_start

con.execute("""
CREATE TABLE IF NOT EXISTS run_log (
    file_name VARCHAR,
    rows_read INTEGER,
    rows_loaded INTEGER,
    rows_set_aside INTEGER,
    time_taken_seconds DOUBLE,
    run_timestamp TIMESTAMP
)
""")

con.execute("""
INSERT INTO run_log VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
""", (
    "TB_tickets_2025_11.csv",
    rows_read,
    rows_loaded,
    rows_set_aside,
    load_time
))

print("\nDuckDB Loading Summary:")
print("Rows read:", rows_read)
print("Rows loaded:", rows_loaded)
print("Rows set aside:", rows_set_aside)
print("Reconciliation:", rows_read == rows_loaded + rows_set_aside)
print("Time taken:", round(load_time, 2), "seconds")

print("\nRun Log:")
print(con.execute("SELECT * FROM run_log").fetchdf())

con.close()