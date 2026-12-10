
import zipfile
import pandas as pd
import duckdb
import time
from pathlib import Path

zip_path = "data/raw/TB_tickets_Nov25_Oct26.zip"
csv_name = "TB_tickets_2025_11.csv"

month_key = "_".join(Path(csv_name).stem.split("_")[-2:])
month_label = pd.to_datetime(
    month_key,
    format="%Y_%m"
).strftime("%B_%Y").lower()

Path("data/processed").mkdir(parents=True, exist_ok=True)
Path("data/quarantine").mkdir(parents=True, exist_ok=True)
Path("data/audit").mkdir(parents=True, exist_ok=True)

processed_path = f"data/processed/{month_label}.parquet"
quarantine_path = f"data/quarantine/{month_label}_quarantine.csv"
excluded_path = f"data/audit/{month_label}_excluded.csv"
duplicate_path = f"data/audit/{month_label}_duplicate_summary.csv"

with zipfile.ZipFile(zip_path, "r") as z:
    if csv_name not in z.namelist():
        raise FileNotFoundError(f"{csv_name} not found in ZIP file")

    with z.open(csv_name) as file:
        df = pd.read_csv(file, dtype={"CUST_ID": "string"})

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
print("Source file:", csv_name)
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


df["CUST_ID"] = (
    df["CUST_ID"]
    .astype("string")
    .str.strip()
    .replace("", pd.NA)
)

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
    "HOME 100": "home",
    "HOME 300": "home",
    "BIZ": "business",
    "BUSINESS": "business"
}

df["PLAN_STANDARDIZED"] = df["PLAN_NORMALIZED"].map(plan_mapping)

unmapped_plans = (
    df["PLAN_STANDARDIZED"].isna() &
    df["PLAN_NORMALIZED"].notna()
)

df.loc[
    unmapped_plans,
    "PLAN_STANDARDIZED"
] = df.loc[unmapped_plans, "PLAN_NORMALIZED"].str.lower()

df.loc[
    df["PLAN_NORMALIZED"].isna(),
    "PLAN_STANDARDIZED"
] = "plan unknown"

print("\nPLAN NORMALIZATION")
print(
    df["PLAN_STANDARDIZED"]
    .value_counts(dropna=False)
    .to_string()
)


created_dates, created_values = parse_dates(df["CREATED"])
closed_dates, closed_values = parse_dates(df["CLOSED"])

print("\nDATE PROCESSING")
print("November 2025 date parsing completed.")

df["CREATED_DATE"] = created_dates
df["CLOSED_DATE"] = closed_dates

df["IS_RESOLVED"] = (
    df["STATE_NORMALIZED"] == "RESOLVED"
)

df["RESOLVED_DATE"] = df["CLOSED_DATE"].where(
    df["IS_RESOLVED"]
)

df["RESOLUTION_HOURS"] = (
    df["RESOLVED_DATE"] - df["CREATED_DATE"]
).dt.total_seconds() / 3600

resolved_tickets = df[
    df["IS_RESOLVED"] &
    df["RESOLVED_DATE"].notna() &
    df["CREATED_DATE"].notna()
]

print("\nRESOLUTION STATUS")
print(df["IS_RESOLVED"].value_counts().to_string())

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

df.loc[
    df["QUARANTINE_REASON"].isna() &
    df["ISSUE_GROUP"].isna(),
    "EXCLUSION_REASON"
] = "UNMAPPED_ISSUE"


df["IS_VOLUME_ELIGIBLE"] = (
    df["QUARANTINE_REASON"].isna() &
    df["ISSUE_GROUP"].notna()
)

df["ANALYSIS_ELIGIBLE"] = (
    df["IS_VOLUME_ELIGIBLE"] &
    df["ISSUE_GROUP"].isin([
        "CONNECTIVITY",
        "SPEED_WIFI"
    ])
)

df["IS_BACKLOG_ELIGIBLE"] = (
    df["QUARANTINE_REASON"].isna() &
    df["ISSUE_GROUP"].notna()
)

df["IS_RESOLUTION_ELIGIBLE"] = (
    df["QUARANTINE_REASON"].isna() &
    df["ISSUE_GROUP"].notna() &
    df["IS_RESOLVED"] &
    df["RESOLVED_DATE"].notna() &
    df["RESOLUTION_HOURS"].ge(0)
)

df["IS_REPEAT_ELIGIBLE"] = (
    df["QUARANTINE_REASON"].isna() &
    df["ISSUE_GROUP"].notna() &
    df["CUST_ID"].notna()
)

df["IS_SLA_ELIGIBLE"] = (
    df["IS_RESOLUTION_ELIGIBLE"] &
    df["PLAN_STANDARDIZED"].isin(["home", "business"])
)

df["IS_VALID_FOR_ANALYSIS"] = df["IS_VOLUME_ELIGIBLE"]


print("\nANALYSIS ELIGIBILITY SUMMARY")

eligibility_columns = [
    "ANALYSIS_ELIGIBLE",
    "IS_VOLUME_ELIGIBLE",
    "IS_BACKLOG_ELIGIBLE",
    "IS_RESOLUTION_ELIGIBLE",
    "IS_REPEAT_ELIGIBLE",
    "IS_SLA_ELIGIBLE"
]

for col in eligibility_columns:
    print(f"\n{col}")
    print(df[col].value_counts(dropna=False).to_string())


quarantine_df = df[
    df["QUARANTINE_REASON"].notna()
].copy()

excluded_df = df[
    df["QUARANTINE_REASON"].isna() &
    df["ISSUE_GROUP"].isna()
].copy()

processed_df = df[
    df["IS_VALID_FOR_ANALYSIS"]
].copy()


private_columns = [
    "CUST_NAME",
    "PHONE"
]

quarantine_output_df = quarantine_df.drop(
    columns=private_columns + ["CUST_ID"],
    errors="ignore"
)

excluded_output_df = excluded_df.drop(
    columns=private_columns + ["CUST_ID"],
    errors="ignore"
)

processed_df = processed_df.drop(
    columns=private_columns,
    errors="ignore"
)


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

valid_ticket_ids = (
    df["TICKET_ID"].notna() &
    df["TICKET_ID"].astype("string").str.strip().ne("")
)

duplicates = df[
    valid_ticket_ids &
    df.duplicated("TICKET_ID", keep=False)
].copy()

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

duplicate_summary.to_csv(duplicate_path)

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

preload_reconciliation = (
    rows_read == rows_loaded_expected + rows_set_aside
)

print("Reconciliation:", preload_reconciliation)

if not preload_reconciliation:
    raise ValueError("Pre-load reconciliation failed")


import_start = time.perf_counter()

con = duckdb.connect("data/civicpulse_nov25_v2.duckdb")

con.execute(f"""
CREATE TABLE IF NOT EXISTS tickets AS
SELECT *, '{csv_name}' AS SOURCE_FILE
FROM read_parquet('{processed_path}')
WHERE 1 = 0
""")

new_columns = {
    "RESOLVED_DATE": "TIMESTAMP",
    "CUST_ID": "VARCHAR",
    "IS_VOLUME_ELIGIBLE": "BOOLEAN",
    "IS_BACKLOG_ELIGIBLE": "BOOLEAN",
    "IS_RESOLUTION_ELIGIBLE": "BOOLEAN",
    "IS_REPEAT_ELIGIBLE": "BOOLEAN",
    "IS_SLA_ELIGIBLE": "BOOLEAN"
}

for column, data_type in new_columns.items():
    con.execute(
        f"ALTER TABLE tickets ADD COLUMN IF NOT EXISTS {column} {data_type}"
    )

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
    WHERE SOURCE_FILE = ?
    """, [csv_name])

    con.execute("""
    INSERT INTO tickets BY NAME
    SELECT
        *,
        ? AS SOURCE_FILE
    FROM read_parquet(?)
    """, [csv_name, processed_path])

    rows_loaded = con.execute("""
    SELECT COUNT(*)
    FROM tickets
    WHERE SOURCE_FILE = ?
    """, [csv_name]).fetchone()[0]

    load_time = time.perf_counter() - import_start

    rows_set_aside = rows_quarantined + rows_excluded

    if rows_read != rows_loaded + rows_set_aside:
        raise ValueError("Database reconciliation failed")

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

print("\nDATABASE TABLE COUNT")
print(
    con.execute(
        "SELECT COUNT(*) FROM tickets WHERE SOURCE_FILE = ?",
        [csv_name]
    ).fetchone()[0]
)

con.close()

print("\nCIVICPULSE PIPELINE COMPLETED")
