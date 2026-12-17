import zipfile
import pandas as pd
import duckdb
import hashlib
import json
import time
import uuid
from pathlib import Path
from datetime import datetime


ZIP_PATH = "data/raw/TB_tickets_Nov25_Oct26.zip"
CSV_NAME = "TB_tickets_2025_11.csv"
DB_PATH = "data/civicpulse_v2.duckdb"

Path("data/processed").mkdir(parents=True, exist_ok=True)
Path("data/quarantine").mkdir(parents=True, exist_ok=True)
Path("data/audit").mkdir(parents=True, exist_ok=True)

month_key = "_".join(Path(CSV_NAME).stem.split("_")[-2:])
reporting_month = pd.to_datetime(month_key, format="%Y_%m")
month_label = reporting_month.strftime("%B_%Y").lower()

processed_path = f"data/processed/{month_label}.parquet"
quarantine_path = f"data/quarantine/{month_label}_quarantine.csv"
excluded_path = f"data/audit/{month_label}_excluded.csv"
duplicate_path = f"data/audit/{month_label}_duplicate_audit.csv"
source_audit_path = f"data/audit/{month_label}_source_rows.csv"

run_id = uuid.uuid4().hex[:20]
run_started_at = datetime.now()
start_time = time.perf_counter()

source_timezone = "IST"
timestamp_adjustment = 0


with zipfile.ZipFile(ZIP_PATH, "r") as z:
    if CSV_NAME not in z.namelist():
        raise FileNotFoundError(CSV_NAME)

    with z.open(CSV_NAME) as file:
        df = pd.read_csv(
            file,
            dtype={
                "TICKET_ID": "string",
                "CUST_ID": "string",
                "CUST_NAME": "string",
                "PHONE": "string"
            }
        )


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

df["SOURCE_FILE"] = CSV_NAME
df["SOURCE_ROW_NUMBER"] = df.index + 2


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


df["TICKET_ID"] = normalize_text(df["TICKET_ID"])
df["CUST_ID"] = normalize_text(df["CUST_ID"])

for col in ["ISSUE", "AREA", "STATE", "VIA", "PLAN"]:
    df[f"{col}_NORMALIZED"] = normalize_text(df[col])


df["SOURCE_ROW_HASH"] = df.apply(
    lambda row: hashlib.sha256(
        json.dumps(
            {
                col: None if pd.isna(row[col]) else str(row[col])
                for col in [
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
            },
            sort_keys=True
        ).encode()
    ).hexdigest(),
    axis=1
)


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

df["CLOSED_DATE_VALID"] = (
    closed_values.isna() | closed_dates.notna()
)

df["IS_RESOLVED"] = (
    df["STATE_NORMALIZED"] == "RESOLVED"
)

df["RESOLVED_DATE"] = df["CLOSED_DATE"].where(
    df["IS_RESOLVED"]
)

df["RESOLVED_AT_METHOD"] = "UNKNOWN"

df.loc[
    df["IS_RESOLVED"] & df["RESOLVED_DATE"].notna(),
    "RESOLVED_AT_METHOD"
] = "CLOSED_TIMESTAMP"

df["IS_RESOLUTION_ESTIMATED"] = False

df["RESOLUTION_HOURS"] = (
    df["RESOLVED_DATE"] - df["CREATED_DATE"]
).dt.total_seconds() / 3600

df["QUARANTINE_REASON"] = pd.NA
df["EXCLUSION_REASON"] = pd.NA


missing_ticket_id = df["TICKET_ID"].isna()

missing_created = (
    created_values.isna() |
    created_dates.isna()
)

missing_issue = df["ISSUE_NORMALIZED"].isna()
missing_state = df["STATE_NORMALIZED"].isna()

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

add_flag(
    ~df["CLOSED_DATE_VALID"],
    "INVALID_CLOSED_DATE"
)

add_flag(
    df["IS_RESOLVED"],
    "RESOLUTION_UNKNOWN"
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

    if group["DUPLICATE_SIGNATURE"].nunique() > 1:

        df.loc[
            indices,
            "QUARANTINE_REASON"
        ] = "DUPLICATE_TICKET_ID"

        add_flag(
            df.index.isin(indices),
            "DUPLICATE_REVIEW_REQUIRED"
        )

    else:
        primary_idx = min(indices)

        df.loc[
            primary_idx,
            "IS_PRIMARY_RECORD"
        ] = True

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

df.loc[
    business_mask,
    "DISPOSITION"
] = "BUSINESS_EXCLUDED"

df.loc[
    business_mask,
    "REASON_CODE"
] = df.loc[
    business_mask,
    "ISSUE_GROUP"
].map({
    "INSTALLATION": "INSTALLATION_TICKET",
    "BILLING": "BILLING_TICKET",
    "TEST": "TEST_TICKET"
})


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
    df["ISSUE_GROUP"].isin([
        "CONNECTIVITY",
        "SPEED_WIFI"
    ])
)


df["HOME_SLA_HOURS"] = 24.0
df["BUSINESS_SLA_HOURS"] = 4.0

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


rows_loaded = len(processed_df)
rows_suppressed = len(duplicate_df)
rows_quarantined = len(quarantine_df)
rows_excluded = len(excluded_df)

rows_set_aside = (
    rows_suppressed +
    rows_quarantined +
    rows_excluded
)

if rows_read != rows_loaded + rows_set_aside:
    raise ValueError("Source row reconciliation failed")


private_columns = ["CUST_NAME", "PHONE"]

processed_df = processed_df.drop(
    columns=private_columns + ["DUPLICATE_SIGNATURE"],
    errors="ignore"
)

quarantine_output = quarantine_df.drop(
    columns=private_columns + ["CUST_ID", "DUPLICATE_SIGNATURE"],
    errors="ignore"
)

excluded_output = excluded_df.drop(
    columns=private_columns + ["CUST_ID", "DUPLICATE_SIGNATURE"],
    errors="ignore"
)

duplicate_output = duplicate_df.drop(
    columns=private_columns + ["CUST_ID", "DUPLICATE_SIGNATURE"],
    errors="ignore"
)


processed_df.to_parquet(processed_path, index=False)
quarantine_output.to_csv(quarantine_path, index=False)
excluded_output.to_csv(excluded_path, index=False)
duplicate_output.to_csv(duplicate_path, index=False)


source_rows = pd.DataFrame({
    "ingestion_run_id": run_id,
    "source_file": CSV_NAME,
    "source_row_number": df["SOURCE_ROW_NUMBER"],
    "ticket_id": df["TICKET_ID"],
    "source_row_hash": df["SOURCE_ROW_HASH"],
    "disposition": df["DISPOSITION"],
    "duplicate_group_id": df["DUPLICATE_GROUP_ID"],
    "is_primary_record": df["IS_PRIMARY_RECORD"],
    "reason_code": df["REASON_CODE"]
})


rejected_rows = pd.DataFrame({
    "SOURCE_FILE": quarantine_df["SOURCE_FILE"],
    "SOURCE_ROW_NUMBER": quarantine_df["SOURCE_ROW_NUMBER"],
    "TICKET_ID": quarantine_df["TICKET_ID"],
    "SOURCE_ROW_HASH": quarantine_df["SOURCE_ROW_HASH"],
    "DISPOSITION": quarantine_df["DISPOSITION"],
    "DUPLICATE_GROUP_ID": quarantine_df["DUPLICATE_GROUP_ID"],
    "IS_PRIMARY_RECORD": quarantine_df["IS_PRIMARY_RECORD"],
    "REASON_CODE": quarantine_df["REASON_CODE"],
    "REASON_DETAIL": quarantine_df["QUARANTINE_REASON"]
})


quality_records = []

for _, row in df.iterrows():
    for flag in row["QUALITY_FLAGS"]:
        quality_records.append({
            "ingestion_run_id": run_id,
            "source_file": CSV_NAME,
            "source_row_number": row["SOURCE_ROW_NUMBER"],
            "ticket_id": row["TICKET_ID"],
            "source_row_hash": row["SOURCE_ROW_HASH"],
            "flag_code": flag
        })


con = duckdb.connect(DB_PATH)

try:
    con.execute("BEGIN TRANSACTION")

    con.register("processed_data", processed_df)
    con.register("source_data", source_rows)
    con.register("rejected_data", rejected_rows)

    con.execute("""
        DELETE FROM fact_tickets
        WHERE SOURCE_FILE = ?
    """, [CSV_NAME])

    con.execute("""
        DELETE FROM ticket_source_rows
        WHERE source_file = ?
    """, [CSV_NAME])

    con.execute("""
        DELETE FROM rejected_rows
        WHERE SOURCE_FILE = ?
    """, [CSV_NAME])

    con.execute("""
        INSERT INTO fact_tickets BY NAME
        SELECT * FROM processed_data
    """)

    con.execute("""
        INSERT INTO ticket_source_rows BY NAME
        SELECT * FROM source_data
    """)

    con.execute("""
        INSERT INTO rejected_rows BY NAME
        SELECT * FROM rejected_data
    """)

    flag_columns = [
        row[1] for row in
        con.execute("PRAGMA table_info('data_quality_flags')").fetchall()
    ]

    if flag_columns:
        con.execute("""
            DELETE FROM data_quality_flags
            WHERE source_file = ?
        """, [CSV_NAME])

        flag_records = []

        for record in quality_records:
            flag_records.append({
                column: record.get(column.lower())
                for column in flag_columns
            })

        flags_df = pd.DataFrame(
            flag_records,
            columns=flag_columns
        )

        if not flags_df.empty:
            con.register("flags_data", flags_df)

            con.execute("""
                INSERT INTO data_quality_flags BY NAME
                SELECT * FROM flags_data
            """)

    run_completed_at = datetime.now()
    load_time = time.perf_counter() - start_time

    con.execute("""
        INSERT INTO ingestion_run_log (
            ingestion_run_id,
            source_file,
            reporting_month,
            source_timezone,
            timestamp_adjustment_minutes,
            rows_read,
            rows_canonical_loaded,
            rows_duplicate_suppressed,
            rows_quarantined,
            rows_business_excluded,
            run_status,
            run_started_at,
            run_completed_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, [
        run_id,
        CSV_NAME,
        reporting_month.date(),
        source_timezone,
        timestamp_adjustment,
        rows_read,
        rows_loaded,
        rows_suppressed,
        rows_quarantined,
        rows_excluded,
        "SUCCESS",
        run_started_at,
        run_completed_at
    ])

    con.execute("COMMIT")

except Exception:
    con.execute("ROLLBACK")
    raise

finally:
    con.close()


print("\nCIVICPULSE VALIDATION SUMMARY")
print("Source file:", CSV_NAME)
print("Rows read:", rows_read)
print("Canonical loaded:", rows_loaded)
print("Duplicate suppressed:", rows_suppressed)
print("Quarantined:", rows_quarantined)
print("Business excluded:", rows_excluded)
print("Rows set aside:", rows_set_aside)
print(
    "Reconciliation:",
    rows_read == rows_loaded + rows_set_aside
)

print("\nOUTPUT FILES")
print("Processed:", processed_path)
print("Quarantine:", quarantine_path)
print("Excluded:", excluded_path)
print("Duplicate audit:", duplicate_path)

print("\nDUCKDB:", DB_PATH)
print("Run ID:", run_id)
print("Processing time:", round(load_time, 2), "seconds")

print("\nCIVICPULSE PIPELINE COMPLETED")