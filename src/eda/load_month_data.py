import zipfile
import pandas as pd
import duckdb
import hashlib
import json
import time
import uuid
from pathlib import Path
from datetime import datetime

import subprocess
import sys

def load():
    run_started_at = datetime.now()
    start_time = time.perf_counter()

    zip_path = "data/raw/TB_tickets_Nov25_Oct26.zip"

    with zipfile.ZipFile(zip_path, "r") as z:
        csv_names = sorted(
            name for name in z.namelist()
            if name.lower().endswith(".csv")
        )

    if not csv_names:
        raise FileNotFoundError("No CSV files found in the ZIP archive")

    return [
        _load_csv(
            csv_name,
            zip_path,
            run_started_at,
            start_time
        )
        for csv_name in csv_names
    ]


def _load_csv(csv_name, zip_path, run_started_at, start_time):

    month_key = "_".join(Path(csv_name).stem.split("_")[-2:])
    reporting_month = pd.to_datetime(month_key, format="%Y_%m")
    month_label = reporting_month.strftime("%B_%Y").lower()

    # Path("data/processed").mkdir(parents=True, exist_ok=True)
    # Path("data/quarantine").mkdir(parents=True, exist_ok=True)
    # Path("data/audit").mkdir(parents=True, exist_ok=True)

    # processed_path = f"data/processed/{month_label}.parquet"
    # quarantine_path = f"data/quarantine/{month_label}_quarantine.csv"
    # excluded_path = f"data/audit/{month_label}_excluded.csv"
    # duplicate_path = f"data/audit/{month_label}_duplicate_audit.csv"
    # source_audit_path = f"data/audit/{month_label}_source_rows.csv"

    # db_path = "data/civicpulse_v3.duckdb"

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

    print("\nFIRST FIVE normal ROWS:")
    print(df.head())

    return {
        "csv_name": csv_name, 
        "df": df,
        "month_label": month_label,
        "rows_read": rows_read,
        "run_started_at": run_started_at,
        "start_time": start_time,
        "reporting_month": reporting_month,
        "timestamp_adjustment": timestamp_adjustment,
        "source_timezone": source_timezone,
        "run_id": run_id
    }