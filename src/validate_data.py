
import zipfile
import pandas as pd
import duckdb
import time
from pathlib import Path

zip_path = "data/raw/TB_tickets_Nov25_Oct26.zip"
csv_name = "TB_tickets_2025_11.csv"

Path("data/processed").mkdir(parents=True, exist_ok=True)
Path("data/quarantine").mkdir(parents=True, exist_ok=True)
Path("data/audit").mkdir(parents=True, exist_ok=True)

with zipfile.ZipFile(zip_path, "r") as z:
    with z.open(csv_name) as file:
        df = pd.read_csv(file)

required_columns = [
    "TICKET_ID",
    "CREATED",
    "CLOSED",
    "ISSUE",
    "AREA",
    "STATE",
    "VIA",
    "PLAN",
    "CUST_ID"
]

missing_columns = [
    col for col in required_columns
    if col not in df.columns
]

if missing_columns:
    raise ValueError(f"Missing columns: {missing_columns}")

rows_read = len(df)

print("\nDATA LOADING")
print("Total rows read:", rows_read)


def normalize_text(series):
    values = series.astype("string").str.strip().str.upper()
    return values.replace("", pd.NA)


def parse_dates(series):
    values = series.astype("string").str.strip()
    values = values.replace("", pd.NA)

    result = pd.Series(
        pd.NaT,
        index=series.index,
        dtype="datetime64[ns]"
    )

    formats = [
        "%d-%m-%Y %H:%M",
        "%Y-%m-%dT%H:%M:%S",
        "%d/%m/%y %I:%M %p"
    ]

    for fmt in formats:
        mask = result.isna() & values.notna()

        parsed = pd.to_datetime(
            values.loc[mask],
            format=fmt,
            errors="coerce"
        )

        result.loc[mask] = parsed

    return result, values


df["ISSUE_NORMALIZED"] = normalize_text(df["ISSUE"])
df["STATE_NORMALIZED"] = normalize_text(df["STATE"])
df["VIA_NORMALIZED"] = normalize_text(df["VIA"])
df["AREA_NORMALIZED"] = normalize_text(df["AREA"])
df["PLAN_NORMALIZED"] = normalize_text(df["PLAN"])

print("\nMISSING VALUE CHECK")

required_fields = [
    "TICKET_ID",
    "CREATED",
    "ISSUE",
    "STATE"
]

for col in required_fields:
    print(f"Missing {col}:", df[col].isna().sum())

print("\nOPTIONAL FIELD CHECK")

for col in ["CLOSED", "AREA", "CUST_ID", "PLAN"]:
    print(f"Missing {col}:", df[col].isna().sum())


issue_mapping = {
    "SLOW SPEED": "SPEED_WIFI",
    "LOW SPEED": "SPEED_WIFI",
    "SPEED ISSUE": "SPEED_WIFI",
    "WIFI ISSUE": "SPEED_WIFI",
    "LINK DOWN": "CONNECTIVITY",
    "LOS / LINK DOWN": "CONNECTIVITY",
    "INTERNET DOWN": "CONNECTIVITY",
    "NO INTERNET": "CONNECTIVITY",
    "NO CONNECTIVITY": "CONNECTIVITY",
    "FREQUENT DISCONNECTION": "CONNECTIVITY",
    "ONT FAULT": "CONNECTIVITY",
    "INSTALLATION": "INSTALLATION",
    "BILLING": "BILLING",
    "TEST": "TEST"
}

df["ISSUE_GROUP"] = df["ISSUE_NORMALIZED"].map(issue_mapping)

print("\nISSUE GROUP SUMMARY")
print(df["ISSUE_GROUP"].value_counts(dropna=False).to_string())

unmapped_issues = df.loc[
    df["ISSUE_GROUP"].isna(),
    "ISSUE_NORMALIZED"
].value_counts(dropna=False)

print("\nUNMAPPED ISSUE CATEGORIES")
print(unmapped_issues.to_string())


plan_mapping = {
    "HOME": "home",
    "BIZ": "business",
    "BUSINESS": "business"
}

df["PLAN_STANDARDIZED"] = (
    df["PLAN_NORMALIZED"]
    .map(plan_mapping)
    .fillna(df["PLAN_NORMALIZED"])
)

print("\nPLAN NORMALIZATION")
print(
    df["PLAN_STANDARDIZED"]
    .value_counts(dropna=False)
    .to_string()
)


df["ANALYSIS_ELIGIBLE"] = (
    df["ISSUE_GROUP"].notna() &
    ~df["ISSUE_GROUP"].isin([
        "INSTALLATION",
        "BILLING",
        "TEST"
    ])
)

print("\nANALYSIS ELIGIBILITY")
print(df["ANALYSIS_ELIGIBLE"].value_counts().to_string())


df["IS_RESOLVED"] = df["STATE_NORMALIZED"].isin([
    "CLOSED",
    "RESOLVED"
])

print("\nRESOLUTION STATUS")
print(df["IS_RESOLVED"].value_counts().to_string())


created_dates, created_values = parse_dates(df["CREATED"])
closed_dates, closed_values = parse_dates(df["CLOSED"])

df["CREATED_DATE"] = created_dates
df["CLOSED_DATE"] = closed_dates

df["RESOLUTION_HOURS"] = (
    df["CLOSED_DATE"] - df["CREATED_DATE"]
).dt.total_seconds() / 3600

resolved_tickets = df[
    df["IS_RESOLVED"] &
    df["CLOSED_DATE"].notna() &
    df["CREATED_DATE"].notna()
]

print("\nRESOLUTION TIME SUMMARY")
print(resolved_tickets["RESOLUTION_HOURS"].describe())

negative_resolution = df[
    df["RESOLUTION_HOURS"] < 0
]

print("\nRESOLUTION TIME VALIDATION")
print("Negative resolution times:", len(negative_resolution))
print(
    "Zero resolution times:",
    (df["RESOLUTION_HOURS"] == 0).sum()
)
print(
    "Positive resolution times:",
    (df["RESOLUTION_HOURS"] > 0).sum()
)


df["QUARANTINE_REASON"] = pd.NA

missing_ticket_id = (
    df["TICKET_ID"].isna() |
    df["TICKET_ID"].astype("string").str.strip().eq("").fillna(False)
)

missing_created = (
    created_values.isna() |
    created_dates.isna()
)

missing_issue = df["ISSUE_NORMALIZED"].isna()
missing_state = df["STATE_NORMALIZED"].isna()

df.loc[
    missing_ticket_id,
    "QUARANTINE_REASON"
] = "MISSING_TICKET_ID"

df.loc[
    df["QUARANTINE_REASON"].isna() & missing_created,
    "QUARANTINE_REASON"
] = "MISSING_OR_INVALID_CREATED_DATE"

df.loc[
    df["QUARANTINE_REASON"].isna() & missing_issue,
    "QUARANTINE_REASON"
] = "MISSING_ISSUE"

df.loc[
    df["QUARANTINE_REASON"].isna() & missing_state,
    "QUARANTINE_REASON"
] = "MISSING_STATE"

invalid_closed = (
    closed_values.notna() &
    closed_dates.isna()
)

df.loc[
    df["QUARANTINE_REASON"].isna() & invalid_closed,
    "QUARANTINE_REASON"
] = "INVALID_CLOSED_DATE"

df.loc[
    df["QUARANTINE_REASON"].isna() &
    (df["RESOLUTION_HOURS"] < 0),
    "QUARANTINE_REASON"
] = "NEGATIVE_RESOLUTION_TIME"


print("\nQUARANTINE SUMMARY")
print(
    df["QUARANTINE_REASON"]
    .value_counts(dropna=False)
    .to_string()
)


df["EXCLUSION_REASON"] = pd.NA

business_exclusions = {
    "TEST": "TEST_TICKET",
    "BILLING": "BILLING_TICKET",
    "INSTALLATION": "INSTALLATION_TICKET"
}

for issue_group, reason in business_exclusions.items():
    df.loc[
        df["QUARANTINE_REASON"].isna() &
        df["ISSUE_GROUP"].eq(issue_group),
        "EXCLUSION_REASON"
    ] = reason

df.loc[
    df["QUARANTINE_REASON"].isna() &
    df["ISSUE_GROUP"].isna(),
    "EXCLUSION_REASON"
] = "UNMAPPED_ISSUE"


df["IS_VALID_FOR_ANALYSIS"] = (
    df["ANALYSIS_ELIGIBLE"] &
    df["QUARANTINE_REASON"].isna()
)

df["IS_VALID_FOR_ANALYSIS"] = (
    df["IS_VALID_FOR_ANALYSIS"] &
    df["EXCLUSION_REASON"].isna()
)


quarantine_df = df[
    df["QUARANTINE_REASON"].notna()
].copy()

excluded_df = df[
    df["EXCLUSION_REASON"].notna()
].copy()

processed_df = df[
    df["IS_VALID_FOR_ANALYSIS"]
].copy()


private_columns = [
    "CUST_NAME",
    "PHONE",
    "CUST_ID"
]

quarantine_output_df = quarantine_df.drop(
    columns=private_columns,
    errors="ignore"
)

excluded_output_df = excluded_df.drop(
    columns=private_columns,
    errors="ignore"
)

processed_df = processed_df.drop(
    columns=private_columns,
    errors="ignore"
)


quarantine_path = "data/quarantine/november_2025_quarantine.csv"
excluded_path = "data/audit/november_2025_excluded.csv"
processed_path = "data/processed/november_2025.parquet"

quarantine_output_df.to_csv(
    quarantine_path,
    index=False
)

excluded_output_df.to_csv(
    excluded_path,
    index=False
)

processed_df.to_parquet(
    processed_path,
    index=False
)

print("\nOUTPUT FILES SAVED")
print("Quarantine:", quarantine_path)
print("Excluded records:", excluded_path)
print("Processed data:", processed_path)


business_cols = [
    "CREATED",
    "CLOSED",
    "ISSUE_NORMALIZED",
    "AREA_NORMALIZED",
    "STATE_NORMALIZED",
    "VIA_NORMALIZED",
    "PLAN_NORMALIZED"
]

duplicates = df[
    df.duplicated("TICKET_ID", keep=False)
]

duplicate_summary = duplicates.groupby("TICKET_ID").agg(
    row_count=("TICKET_ID", "size"),
    **{
        f"{col}_versions": (
            col,
            lambda s: s.nunique(dropna=False)
        )
        for col in business_cols
    }
)

version_cols = [
    f"{col}_versions"
    for col in business_cols
]

duplicate_summary["HAS_CONFLICT"] = (
    duplicate_summary[version_cols].gt(1).any(axis=1)
)

print("\nDUPLICATE INVESTIGATION")
print("Duplicate IDs:", len(duplicate_summary))
print(
    "IDs with conflicts:",
    duplicate_summary["HAS_CONFLICT"].sum()
)
print(
    "IDs without conflicts:",
    (~duplicate_summary["HAS_CONFLICT"]).sum()
)


rows_loaded_expected = len(processed_df)
rows_quarantined = len(quarantine_df)
rows_excluded = len(excluded_df)

rows_set_aside = rows_quarantined + rows_excluded

print("\nPRE-LOAD RECONCILIATION")
print("Rows read:", rows_read)
print("Rows ready to load:", rows_loaded_expected)
print("Rows quarantined:", rows_quarantined)
print("Rows excluded or unmapped:", rows_excluded)
print("Rows set aside:", rows_set_aside)

print(
    "Reconciliation:",
    rows_read == rows_loaded_expected + rows_set_aside
)


import_start = time.perf_counter()

con = duckdb.connect("data/civicpulse_nov25_v2.duckdb")

con.execute("""
CREATE TABLE IF NOT EXISTS tickets AS
SELECT *, 'TB_tickets_2025_11.csv' AS SOURCE_FILE
FROM read_parquet('data/processed/november_2025.parquet')
WHERE 1 = 0
""")

con.execute("""
CREATE TABLE IF NOT EXISTS run_log (
    file_name VARCHAR,
    rows_read INTEGER,
    rows_loaded INTEGER,
    rows_quarantined INTEGER,
    rows_excluded INTEGER,
    rows_set_aside INTEGER,
    time_taken_seconds DOUBLE,
    run_timestamp TIMESTAMP
)
""")

try:
    con.execute("BEGIN TRANSACTION")

    con.execute("""
    DELETE FROM tickets
    WHERE SOURCE_FILE = 'TB_tickets_2025_11.csv'
    """)

    con.execute("""
    INSERT INTO tickets
    SELECT *, 'TB_tickets_2025_11.csv' AS SOURCE_FILE
    FROM read_parquet('data/processed/november_2025.parquet')
    """)

    rows_loaded = con.execute("""
    SELECT COUNT(*)
    FROM tickets
    WHERE SOURCE_FILE = 'TB_tickets_2025_11.csv'
    """).fetchone()[0]

    load_time = time.perf_counter() - import_start

    rows_set_aside = rows_quarantined + rows_excluded

    if rows_read != rows_loaded + rows_set_aside:
        raise ValueError("Reconciliation failed")

    con.execute("""
    INSERT INTO run_log VALUES (
        ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP
    )
    """, (
        csv_name,
        rows_read,
        rows_loaded,
        rows_quarantined,
        rows_excluded,
        rows_set_aside,
        load_time
    ))

    con.execute("COMMIT")

except Exception:
    con.execute("ROLLBACK")
    con.close()
    raise


print("\nDUCKDB LOADING SUMMARY")
print("Rows read:", rows_read)
print("Rows loaded:", rows_loaded)
print("Rows quarantined:", rows_quarantined)
print("Rows excluded:", rows_excluded)
print("Rows set aside:", rows_set_aside)

print(
    "Reconciliation:",
    rows_read == rows_loaded + rows_set_aside
)

print("Time taken:", round(load_time, 2), "seconds")

print("\nDUCKDB RUN LOG")
print(
    con.execute(
        "SELECT * FROM run_log ORDER BY run_timestamp DESC"
    ).fetchdf()
)

con.close()

print("\nCIVICPULSE PIPELINE COMPLETED")
