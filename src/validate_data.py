
import zipfile
import pandas as pd
import duckdb
import hashlib
import json
import time
import uuid
from pathlib import Path
from datetime import datetime

run_started_at = datetime.now()
start_time = time.perf_counter()

zip_path = "data/raw/TB_tickets_Nov25_Oct26.zip"
csv_name = "TB_tickets_2025_11.csv"

month_key = "_".join(Path(csv_name).stem.split("_")[-2:])
reporting_month = pd.to_datetime(month_key, format="%Y_%m")
month_label = reporting_month.strftime("%B_%Y").lower()

Path("data/processed").mkdir(parents=True, exist_ok=True)
Path("data/quarantine").mkdir(parents=True, exist_ok=True)
Path("data/audit").mkdir(parents=True, exist_ok=True)

processed_path = f"data/processed/{month_label}.parquet"
quarantine_path = f"data/quarantine/{month_label}_quarantine.csv"
excluded_path = f"data/audit/{month_label}_excluded.csv"
duplicate_path = f"data/audit/{month_label}_duplicate_audit.csv"
source_audit_path = f"data/audit/{month_label}_source_rows.csv"

db_path = "data/civicpulse_v3.duckdb"

run_id = uuid.uuid4().hex[:20]

source_timezone = (
    "UTC" if reporting_month == pd.Timestamp("2026-10-01")
    else "IST"
)

timestamp_adjustment = (
    330 if source_timezone == "UTC" else 0
)

with zipfile.ZipFile(zip_path, "r") as z:
    if csv_name not in z.namelist():
        raise FileNotFoundError(csv_name)

    with z.open(csv_name) as file:
        df = pd.read_csv(
            file,
            dtype={
                "TICKET_ID": "string",
                "CUST_ID": "string",
                "CUST_NAME": "string",
                "PHONE": "string"
            }
        )

print("\nSOURCE FILE:", csv_name)
print("\nCOLUMN NAMES:")
print(df.columns.tolist())
print("\nFIRST FIVE ROWS:")
print(df.head())

required_columns = [
    "TICKET_ID",
    "CREATED",
    "CLOSED",
    "ISSUE",
    "AREA",
    "STATE",
    "VIA",
    "CUST_ID",
    "PLAN"
]

missing_columns = [
    col for col in required_columns
    if col not in df.columns
]

if missing_columns:
    raise ValueError(f"Missing columns: {missing_columns}")

rows_read = len(df)

df["SOURCE_FILE"] = csv_name
df["SOURCE_ROW_NUMBER"] = df.index + 2

df["SOURCE_ROW_KEY"] = df["SOURCE_ROW_NUMBER"].apply(
    lambda row: int(
        hashlib.sha256(
            f"{csv_name}_{row}".encode()
        ).hexdigest()[:15],
        16
    )
)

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
        "%d/%m/%y %I:%M %p",
        "%Y-%m-%d %H:%M:%S",
        "%d-%m-%Y %H:%M:%S",
        "%Y-%m-%dT%H:%M:%S.%f"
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

df["TICKET_ID"] = (
    df["TICKET_ID"]
    .astype("string")
    .str.strip()
    .replace("", pd.NA)
)

df["CUST_ID"] = (
    df["CUST_ID"]
    .astype("string")
    .str.strip()
    .replace("", pd.NA)
)

for col in ["ISSUE", "AREA", "STATE", "VIA", "PLAN"]:
    df[f"{col}_NORMALIZED"] = normalize_text(df[col])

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

plan_mapping = {
    "HOME": "HOME",
    "HOME 100": "HOME",
    "HOME 300": "HOME",
    "BIZ": "BUSINESS",
    "BUSINESS": "BUSINESS"
}

df["PLAN_STANDARDIZED"] = (
    df["PLAN_NORMALIZED"]
    .map(plan_mapping)
    .fillna("PLAN UNKNOWN")
)

df["PLAN_TYPE"] = df["PLAN_STANDARDIZED"]

df["AREA_STANDARDIZED"] = (
    df["AREA_NORMALIZED"].fillna("UNALLOCATED")
)

created_dates, created_values = parse_dates(df["CREATED"])
closed_dates, closed_values = parse_dates(df["CLOSED"])

df["CREATED_DATE_RAW"] = created_values
df["CLOSED_DATE_RAW"] = closed_values

df["CREATED_DATE"] = (
    created_dates +
    pd.to_timedelta(timestamp_adjustment, unit="m")
)

df["CLOSED_DATE"] = (
    closed_dates +
    pd.to_timedelta(timestamp_adjustment, unit="m")
)

df["SOURCE_TIMEZONE"] = source_timezone
df["TIMESTAMP_ADJUSTMENT_MINUTES"] = timestamp_adjustment

df["IS_RESOLVED"] = (
    df["STATE_NORMALIZED"] == "RESOLVED"
)

df["RESOLVED_DATE"] = pd.NaT
df["RESOLVED_AT_METHOD"] = "UNKNOWN"
df["IS_RESOLUTION_ESTIMATED"] = False
df["RESOLUTION_HOURS"] = pd.NA

df["QUARANTINE_REASON"] = pd.NA
df["EXCLUSION_REASON"] = pd.NA

missing_ticket_id = df["TICKET_ID"].isna()

missing_created = (
    created_values.isna() |
    created_dates.isna()
)

missing_issue = df["ISSUE_NORMALIZED"].isna()
missing_state = df["STATE_NORMALIZED"].isna()

invalid_closed = (
    closed_values.notna() &
    closed_dates.isna()
)

closed_before_created = (
    created_dates.notna() &
    closed_dates.notna() &
    (closed_dates < created_dates)
)

validation_rules = [
    (missing_ticket_id, "MISSING_TICKET_ID"),
    (missing_created, "MISSING_OR_INVALID_CREATED_DATE"),
    (missing_issue, "MISSING_ISSUE"),
    (missing_state, "MISSING_STATE"),
    (closed_before_created, "CLOSED_BEFORE_CREATED")
]

for condition, reason in validation_rules:
    mask = df["QUARANTINE_REASON"].isna() & condition
    df.loc[mask, "QUARANTINE_REASON"] = reason

df["QUALITY_FLAGS"] = [[] for _ in range(len(df))]

def add_flag(mask, flag):
    for idx in df.index[mask]:
        df.at[idx, "QUALITY_FLAGS"].append(flag)

add_flag(df["CUST_ID"].isna(), "MISSING_CUSTOMER_ID")

add_flag(
    df["PLAN_STANDARDIZED"] == "PLAN UNKNOWN",
    "PLAN_UNKNOWN"
)

add_flag(
    df["AREA_STANDARDIZED"] == "UNALLOCATED",
    "AREA_UNALLOCATED"
)

add_flag(
    df["ISSUE_GROUP"].isna() & ~missing_issue,
    "UNMAPPED_ISSUE"
)

add_flag(invalid_closed, "INVALID_CLOSED_DATE")

add_flag(
    df["IS_RESOLVED"],
    "RESOLUTION_UNKNOWN"
)

df["SOURCE_ROW_HASH"] = df.apply(
    lambda row: hashlib.sha256(
        json.dumps(
            {
                col: (
                    None if pd.isna(row[col])
                    else str(row[col])
                )
                for col in [
                    "TICKET_ID",
                    "CREATED",
                    "CLOSED",
                    "ISSUE",
                    "AREA",
                    "STATE",
                    "VIA",
                    "PLAN"
                ]
            },
            sort_keys=True
        ).encode()
    ).hexdigest(),
    axis=1
)

comparison_columns = [
    "CREATED",
    "CLOSED",
    "ISSUE_NORMALIZED",
    "AREA_NORMALIZED",
    "STATE_NORMALIZED",
    "VIA_NORMALIZED",
    "PLAN_NORMALIZED",
    "CUST_ID"
]

df["DUPLICATE_SIGNATURE"] = (
    df[comparison_columns]
    .astype("string")
    .fillna("<NULL>")
    .agg("|".join, axis=1)
)

df["DUPLICATE_GROUP_ID"] = pd.NA
df["IS_PRIMARY_RECORD"] = False
df["DISPOSITION"] = pd.NA
df["REASON_CODE"] = pd.NA

valid_for_duplicate_check = (
    df["QUARANTINE_REASON"].isna() &
    df["TICKET_ID"].notna()
)

duplicate_groups = df.loc[
    valid_for_duplicate_check
].groupby("TICKET_ID").groups

for ticket_id, indices in duplicate_groups.items():

    if len(indices) <= 1:
        continue

    group = df.loc[indices]

    group_id = hashlib.sha256(
        str(ticket_id).encode()
    ).hexdigest()[:16]

    df.loc[indices, "DUPLICATE_GROUP_ID"] = group_id

    signatures = group["DUPLICATE_SIGNATURE"].nunique()

    if signatures > 1:
        df.loc[indices, "QUARANTINE_REASON"] = (
            "DUPLICATE_TICKET_ID"
        )

        add_flag(
            df.index.isin(indices),
            "DUPLICATE_REVIEW_REQUIRED"
        )

    else:
        primary_idx = min(indices)

        df.loc[primary_idx, "IS_PRIMARY_RECORD"] = True

        suppressed_indices = [
            idx for idx in indices
            if idx != primary_idx
        ]

        df.loc[
            suppressed_indices,
            "DISPOSITION"
        ] = "DUPLICATE_SUPPRESSED"

        df.loc[
            suppressed_indices,
            "REASON_CODE"
        ] = "DUPLICATE_COPY_SUPPRESSED"

excluded_groups = [
    "INSTALLATION",
    "BILLING",
    "TEST"
]

scope_exclusion = df["ISSUE_GROUP"].isin(excluded_groups)

business_mask = (
    df["QUARANTINE_REASON"].isna() &
    df["DISPOSITION"].isna() &
    scope_exclusion
)

df.loc[business_mask, "DISPOSITION"] = "BUSINESS_EXCLUDED"

df.loc[business_mask, "REASON_CODE"] = (
    df.loc[business_mask, "ISSUE_GROUP"]
    .map({
        "INSTALLATION": "INSTALLATION_TICKET",
        "BILLING": "BILLING_TICKET",
        "TEST": "TEST_TICKET"
    })
)

quarantine_mask = df["QUARANTINE_REASON"].notna()

df.loc[
    quarantine_mask,
    "DISPOSITION"
] = "QUARANTINED"

df.loc[
    quarantine_mask,
    "REASON_CODE"
] = df.loc[
    quarantine_mask,
    "QUARANTINE_REASON"
]

canonical_mask = (
    df["DISPOSITION"].isna() &
    df["QUARANTINE_REASON"].isna()
)

df.loc[
    canonical_mask,
    "DISPOSITION"
] = "CANONICAL_LOADED"

df["IS_ANALYSIS_ELIGIBLE"] = (
    df["DISPOSITION"].eq("CANONICAL_LOADED") &
    df["ISSUE_GROUP"].notna()
)

df["IS_REPEAT_ELIGIBLE"] = (
    df["IS_ANALYSIS_ELIGIBLE"] &
    df["CUST_ID"].notna() &
    df["ISSUE_GROUP"].isin(["CONNECTIVITY", "SPEED_WIFI"])
)

df["SLA_TARGET_HOURS"] = df["PLAN_TYPE"].map({
    "HOME": 24.0,
    "BUSINESS": 4.0
})

df["IS_SLA_ELIGIBLE"] = (
    df["IS_ANALYSIS_ELIGIBLE"] &
    df["SLA_TARGET_HOURS"].notna()
)

df.loc[
    ~df["IS_SLA_ELIGIBLE"],
    "SLA_TARGET_HOURS"
] = pd.NA

processed_df = df[
    df["DISPOSITION"] == "CANONICAL_LOADED"
].copy()

quarantine_df = df[
    df["DISPOSITION"] == "QUARANTINED"
].copy()

excluded_df = df[
    df["DISPOSITION"] == "BUSINESS_EXCLUDED"
].copy()

duplicate_df = df[
    df["DISPOSITION"] == "DUPLICATE_SUPPRESSED"
].copy()

private_columns = ["CUST_NAME", "PHONE"]

processed_df = processed_df.drop(
    columns=private_columns + [
        "DUPLICATE_SIGNATURE",
        "QUALITY_FLAGS"
    ],
    errors="ignore"
)

processed_df["TICKET_KEY"] = processed_df["SOURCE_ROW_KEY"]

quarantine_output = quarantine_df.drop(
    columns=private_columns + [
        "CUST_ID",
        "DUPLICATE_SIGNATURE",
        "QUALITY_FLAGS"
    ],
    errors="ignore"
)

excluded_output = excluded_df.drop(
    columns=private_columns + [
        "CUST_ID",
        "DUPLICATE_SIGNATURE",
        "QUALITY_FLAGS"
    ],
    errors="ignore"
)

duplicate_output = duplicate_df.drop(
    columns=private_columns + [
        "CUST_ID",
        "DUPLICATE_SIGNATURE",
        "QUALITY_FLAGS"
    ],
    errors="ignore"
)

processed_df.to_parquet(processed_path, index=False)
quarantine_output.to_csv(quarantine_path, index=False)
excluded_output.to_csv(excluded_path, index=False)
duplicate_output.to_csv(duplicate_path, index=False)

source_rows = pd.DataFrame({
    "source_row_key": df["SOURCE_ROW_KEY"],
    "source_file": df["SOURCE_FILE"],
    "source_row_number": df["SOURCE_ROW_NUMBER"],
    "ticket_id": df["TICKET_ID"],
    "source_row_hash": df["SOURCE_ROW_HASH"],
    "disposition": df["DISPOSITION"],
    "duplicate_group_id": df["DUPLICATE_GROUP_ID"],
    "is_primary_record": df["IS_PRIMARY_RECORD"],
    "reason_code": df["REASON_CODE"]
})

source_rows["ingestion_run_id"] = run_id

source_rows.to_csv(source_audit_path, index=False)

rows_loaded = int(
    (df["DISPOSITION"] == "CANONICAL_LOADED").sum()
)

rows_suppressed = int(
    (df["DISPOSITION"] == "DUPLICATE_SUPPRESSED").sum()
)

rows_quarantined = int(
    (df["DISPOSITION"] == "QUARANTINED").sum()
)

rows_excluded = int(
    (df["DISPOSITION"] == "BUSINESS_EXCLUDED").sum()
)

rows_set_aside = (
    rows_suppressed +
    rows_quarantined +
    rows_excluded
)

if rows_read != rows_loaded + rows_set_aside:
    raise ValueError("Row reconciliation failed")

quality_records = []

for _, row in df.iterrows():
    for flag in row["QUALITY_FLAGS"]:
        quality_records.append({
            "source_row_key": row["SOURCE_ROW_KEY"],
            "source_file": csv_name,
            "ingestion_run_id": run_id,
            "flag_code": flag
        })

quality_df = pd.DataFrame(
    quality_records,
    columns=[
        "source_row_key",
        "source_file",
        "ingestion_run_id",
        "flag_code"
    ]
)

rejected_df = source_rows[
    source_rows["disposition"] == "QUARANTINED"
][[
    "source_row_key",
    "source_file",
    "ingestion_run_id",
    "reason_code"
]].copy()

rejected_df = rejected_df.rename(
    columns={"reason_code": "reason_detail"}
)

rejected_df["rejected_at"] = datetime.now()

load_time = time.perf_counter() - start_time
run_completed_at = datetime.now()

con = duckdb.connect(db_path)

try:
    con.execute("BEGIN TRANSACTION")

    con.register("processed_data", processed_df)
    con.register("source_data", source_rows)
    con.register("rejected_data", rejected_df)
    con.register("quality_data", quality_df)

    con.execute("""
    CREATE TABLE IF NOT EXISTS fact_tickets AS
    SELECT * FROM processed_data WHERE 1=0
    """)

    con.execute("""
    CREATE TABLE IF NOT EXISTS ticket_source_rows (
        source_row_key BIGINT PRIMARY KEY,
        ingestion_run_id VARCHAR,
        source_file VARCHAR,
        source_row_number BIGINT,
        ticket_id VARCHAR,
        source_row_hash VARCHAR,
        disposition VARCHAR,
        duplicate_group_id VARCHAR,
        is_primary_record BOOLEAN,
        reason_code VARCHAR
    )
    """)

    con.execute("""
    CREATE TABLE IF NOT EXISTS rejected_rows (
        source_row_key BIGINT,
        source_file VARCHAR,
        ingestion_run_id VARCHAR,
        reason_detail VARCHAR,
        rejected_at TIMESTAMP
    )
    """)

    con.execute("""
    CREATE TABLE IF NOT EXISTS data_quality_flags (
        source_row_key BIGINT,
        source_file VARCHAR,
        ingestion_run_id VARCHAR,
        flag_code VARCHAR
    )
    """)

    con.execute("""
    CREATE TABLE IF NOT EXISTS ingestion_run_log (
        ingestion_run_id VARCHAR,
        source_file VARCHAR,
        reporting_month DATE,
        source_timezone VARCHAR,
        timestamp_adjustment_minutes INTEGER,
        rows_read BIGINT,
        rows_loaded BIGINT,
        rows_set_aside BIGINT,
        rows_duplicate_suppressed BIGINT,
        rows_quarantined BIGINT,
        rows_business_excluded BIGINT,
        run_status VARCHAR,
        run_started_at TIMESTAMP,
        run_completed_at TIMESTAMP,
        processing_seconds DOUBLE
    )
    """)

    con.execute("""
    DELETE FROM fact_tickets
    WHERE SOURCE_FILE = ?
    """, [csv_name])

    con.execute("""
    DELETE FROM ticket_source_rows
    WHERE source_file = ?
    """, [csv_name])

    con.execute("""
    DELETE FROM rejected_rows
    WHERE source_file = ?
    """, [csv_name])

    con.execute("""
    DELETE FROM data_quality_flags
    WHERE source_file = ?
    """, [csv_name])

    con.execute("""
    INSERT INTO fact_tickets
    SELECT * FROM processed_data
    """)

    con.execute("""
    INSERT INTO ticket_source_rows
    SELECT
        source_row_key,
        ingestion_run_id,
        source_file,
        source_row_number,
        ticket_id,
        source_row_hash,
        disposition,
        duplicate_group_id,
        is_primary_record,
        reason_code
    FROM source_data
    """)

    con.execute("""
    INSERT INTO rejected_rows
    SELECT * FROM rejected_data
    """)

    con.execute("""
    INSERT INTO data_quality_flags
    SELECT * FROM quality_data
    """)

    con.execute("""
    INSERT INTO ingestion_run_log VALUES (
        ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
        'SUCCESS', ?, ?, ?
    )
    """, [
        run_id,
        csv_name,
        reporting_month.date(),
        source_timezone,
        timestamp_adjustment,
        rows_read,
        rows_loaded,
        rows_set_aside,
        rows_suppressed,
        rows_quarantined,
        rows_excluded,
        run_started_at,
        run_completed_at,
        load_time
    ])

    con.execute("COMMIT")

except Exception:
    con.execute("ROLLBACK")
    raise

finally:
    con.close()

print("\nCIVICPULSE VALIDATION SUMMARY")
print("Source:", csv_name)
print("Timezone:", source_timezone)
print("Adjustment:", timestamp_adjustment)
print("Rows read:", rows_read)
print("Rows loaded:", rows_loaded)
print("Rows set aside:", rows_set_aside)
print("Duplicate suppressed:", rows_suppressed)
print("Quarantined:", rows_quarantined)
print("Business excluded:", rows_excluded)
print("Reconciliation:", rows_read == rows_loaded + rows_set_aside)
print("Quality flags:", len(quality_df))
print("Processing time:", round(load_time, 2), "seconds")
print("Run ID:", run_id)
print("DuckDB:", db_path)

print("\nCIVICPULSE PIPELINE COMPLETED")
