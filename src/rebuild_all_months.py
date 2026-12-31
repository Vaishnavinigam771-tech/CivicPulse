
import duckdb
import pandas as pd
from pathlib import Path
from datetime import datetime
from uuid import uuid4

ROOT = Path(__file__).resolve().parent.parent
BASE = ROOT / "data" / "rebuild_inputs"
DB_PATH = ROOT / "data" / "civicpulse_week4_portable_test.duckdb"
SQL_DIR = ROOT / "sql"

MONTHS = [
    "november_2025",
    "december_2025",
    "january_2026",
    "february_2026",
    "march_2026",
    "april_2026",
    "may_2026",
    "june_2026",
    "july_2026",
    "august_2026",
    "september_2026",
    "october_2026"
]

FACT_COLUMNS = [
    "TICKET_ID", "CREATED", "CLOSED", "ISSUE", "AREA", "STATE",
    "VIA", "CUST_ID", "PLAN", "SOURCE_FILE", "SOURCE_ROW_NUMBER",
    "ISSUE_NORMALIZED", "AREA_NORMALIZED", "STATE_NORMALIZED",
    "VIA_NORMALIZED", "PLAN_NORMALIZED", "ISSUE_GROUP",
    "PLAN_STANDARDIZED", "PLAN_TYPE", "AREA_STANDARDIZED",
    "CREATED_DATE_RAW", "CLOSED_DATE_RAW", "CREATED_DATE",
    "CLOSED_DATE", "SOURCE_TIMEZONE",
    "TIMESTAMP_ADJUSTMENT_MINUTES", "CLOSED_DATE_VALID",
    "IS_RESOLVED", "RESOLVED_DATE", "RESOLVED_AT_METHOD",
    "IS_RESOLUTION_ESTIMATED", "RESOLUTION_HOURS", "QUALITY_FLAGS",
    "SOURCE_ROW_HASH", "DUPLICATE_GROUP_ID", "IS_PRIMARY_RECORD",
    "DISPOSITION", "IS_ANALYSIS_ELIGIBLE", "IS_REPEAT_ELIGIBLE",
    "IS_SLA_ELIGIBLE", "BUSINESS_SLA_HOURS", "HOME_SLA_HOURS",
    "SLA_TARGET_HOURS", "__index_level_0__"
]

EXPECTED_FACT = 29557
EXPECTED_SOURCE = 34760
EXPECTED_REJECTED = 1532
EXPECTED_DUPLICATES = 235
EXPECTED_EXCLUDED = 3436


def create_tables(con):
    statements = [
        """
        CREATE TABLE fact_tickets (
            TICKET_ID VARCHAR,
            CREATED VARCHAR,
            CLOSED VARCHAR,
            ISSUE VARCHAR,
            AREA VARCHAR,
            STATE VARCHAR,
            VIA VARCHAR,
            CUST_ID VARCHAR,
            PLAN VARCHAR,
            SOURCE_FILE VARCHAR,
            SOURCE_ROW_NUMBER BIGINT,
            ISSUE_NORMALIZED VARCHAR,
            AREA_NORMALIZED VARCHAR,
            STATE_NORMALIZED VARCHAR,
            VIA_NORMALIZED VARCHAR,
            PLAN_NORMALIZED VARCHAR,
            ISSUE_GROUP VARCHAR,
            PLAN_STANDARDIZED VARCHAR,
            PLAN_TYPE VARCHAR,
            AREA_STANDARDIZED VARCHAR,
            CREATED_DATE_RAW VARCHAR,
            CLOSED_DATE_RAW VARCHAR,
            CREATED_DATE TIMESTAMP_NS,
            CLOSED_DATE TIMESTAMP_NS,
            SOURCE_TIMEZONE VARCHAR,
            TIMESTAMP_ADJUSTMENT_MINUTES BIGINT,
            CLOSED_DATE_VALID BOOLEAN,
            IS_RESOLVED BOOLEAN,
            RESOLVED_DATE TIMESTAMP_NS,
            RESOLVED_AT_METHOD VARCHAR,
            IS_RESOLUTION_ESTIMATED BOOLEAN,
            RESOLUTION_HOURS DOUBLE,
            QUARANTINE_REASON "NULL",
            EXCLUSION_REASON "NULL",
            QUALITY_FLAGS VARCHAR[],
            SOURCE_ROW_HASH VARCHAR,
            DUPLICATE_GROUP_ID VARCHAR,
            IS_PRIMARY_RECORD BOOLEAN,
            DISPOSITION VARCHAR,
            REASON_CODE "NULL",
            IS_ANALYSIS_ELIGIBLE BOOLEAN,
            IS_REPEAT_ELIGIBLE BOOLEAN,
            IS_SLA_ELIGIBLE BOOLEAN,
            BUSINESS_SLA_HOURS DOUBLE,
            HOME_SLA_HOURS DOUBLE,
            SLA_TARGET_HOURS DOUBLE,
            __index_level_0__ BIGINT
        )
        """,
        """
        CREATE TABLE ticket_source_rows (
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
        """,
        """
        CREATE TABLE rejected_rows (
            SOURCE_FILE VARCHAR,
            SOURCE_ROW_NUMBER BIGINT,
            TICKET_ID VARCHAR,
            SOURCE_ROW_HASH VARCHAR,
            DISPOSITION VARCHAR,
            DUPLICATE_GROUP_ID VARCHAR,
            IS_PRIMARY_RECORD BOOLEAN,
            REASON_CODE VARCHAR,
            REASON_DETAIL VARCHAR
        )
        """,
        """
        CREATE TABLE data_quality_flags (
            source_file VARCHAR,
            source_row_number BIGINT,
            ticket_id VARCHAR,
            flag_code VARCHAR
        )
        """,
        """
        CREATE TABLE ingestion_run_log (
            ingestion_run_id VARCHAR,
            source_file VARCHAR,
            reporting_month DATE,
            source_timezone VARCHAR,
            timestamp_adjustment_minutes INTEGER,
            rows_read BIGINT,
            rows_canonical_loaded BIGINT,
            rows_duplicate_suppressed BIGINT,
            rows_quarantined BIGINT,
            rows_business_excluded BIGINT,
            run_status VARCHAR,
            run_started_at TIMESTAMP,
            run_completed_at TIMESTAMP
        )
        """
    ]

    for statement in statements:
        con.execute(statement)


def make_quality_flags(df):
    flags = [[] for _ in range(len(df))]

    def add_flag(mask, flag):
        mask = pd.Series(mask).fillna(False).reset_index(drop=True)
        for position, value in enumerate(mask):
            if value:
                flags[position].append(flag)

    add_flag(df["CUST_ID"].isna(), "MISSING_CUSTOMER_ID")
    add_flag(df["PLAN_STANDARDIZED"] == "PLAN UNKNOWN", "PLAN_UNKNOWN")
    add_flag(df["AREA_STANDARDIZED"] == "UNALLOCATED", "AREA_UNALLOCATED")
    add_flag(
        df["ISSUE_GROUP"].isna() & df["ISSUE_NORMALIZED"].notna(),
        "UNMAPPED_ISSUE"
    )

    closed_valid = (
        df["CLOSED_DATE_RAW"].isna() |
        df["CLOSED_DATE"].notna()
    )

    add_flag(~closed_valid, "INVALID_CLOSED_DATE")
    add_flag(
    df["IS_RESOLVED"] & df["RESOLVED_DATE"].isna(),
    "RESOLUTION_UNKNOWN"
)
    return flags, closed_valid


def main():
    if DB_PATH.exists():
        raise FileExistsError(
            f"{DB_PATH} already exists. It will not be overwritten."
        )

    if not BASE.exists():
        raise FileNotFoundError(f"Source folder not found: {BASE}")

    if len(list((BASE / "processed").glob("*.parquet"))) != 12:
        raise ValueError("Expected exactly 12 processed Parquet files")

    if len(list((BASE / "audit").glob("*_source_rows.csv"))) != 12:
        raise ValueError("Expected exactly 12 source audit CSV files")

    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(DB_PATH))

    total_source = 0
    total_fact = 0
    total_rejected = 0
    total_duplicates = 0
    total_excluded = 0
    all_source_keys = set()
    all_ticket_ids = set()

    try:
        con.execute("BEGIN TRANSACTION")
        create_tables(con)

        for month in MONTHS:
            parquet_path = BASE / "processed" / f"{month}.parquet"
            audit_path = BASE / "audit" / f"{month}_source_rows.csv"

            if not parquet_path.exists() or not audit_path.exists():
                raise FileNotFoundError(f"Missing files for {month}")

            df = pd.read_parquet(parquet_path)
            source = pd.read_csv(audit_path)

            if df.empty or source.empty:
                raise ValueError(f"{month}: empty input")

            required = set(FACT_COLUMNS) - {
                "CLOSED_DATE_VALID",
                "QUALITY_FLAGS",
                "BUSINESS_SLA_HOURS",
                "HOME_SLA_HOURS",
                "__index_level_0__"
            }

            missing = required - set(df.columns)
            if missing:
                raise ValueError(f"{month}: missing columns {missing}")

            required_source = {
                "source_row_key", "source_file", "source_row_number",
                "ticket_id", "source_row_hash", "disposition",
                "duplicate_group_id", "is_primary_record", "reason_code"
            }

            if not required_source.issubset(source.columns):
                raise ValueError(f"{month}: source audit schema mismatch")

            if source["source_file"].nunique() != 1:
                raise ValueError(f"{month}: multiple source file names")

            if source["source_row_key"].isna().any():
                raise ValueError(f"{month}: null source row key")

            month_keys = set(source["source_row_key"].tolist())

            if all_source_keys.intersection(month_keys):
                raise ValueError(f"{month}: duplicate source row keys")

            all_source_keys.update(month_keys)

            if source["source_row_number"].duplicated().any():
                raise ValueError(f"{month}: duplicate source row numbers")

            if df["TICKET_ID"].isna().any():
                raise ValueError(f"{month}: null canonical ticket ID")

            if df["TICKET_ID"].duplicated().any():
                raise ValueError(f"{month}: duplicate canonical ticket IDs")

            month_ids = set(df["TICKET_ID"].astype(str))

            if all_ticket_ids.intersection(month_ids):
                raise ValueError(f"{month}: ticket ID already loaded")

            all_ticket_ids.update(month_ids)

            counts = source["disposition"].value_counts().to_dict()

            canonical_count = counts.get("CANONICAL_LOADED", 0)
            duplicate_count = (
                counts.get("DUPLICATE_SUPPRESSED", 0)
                + counts.get("DUPLICATE_COPY_SUPPRESSED", 0)
            )
            quarantine_count = counts.get("QUARANTINED", 0)
            business_count = counts.get("BUSINESS_EXCLUDED", 0)

            canonical_source = source[
                source["disposition"] == "CANONICAL_LOADED"
            ]

            parquet_ids = set(
                df["TICKET_ID"].dropna().astype(str)
            )
            audit_ids = set(
                canonical_source["ticket_id"].dropna().astype(str)
            )

            parquet_keys = set(
                df["SOURCE_ROW_KEY"].dropna().astype(str)
            )
            audit_keys = set(
                canonical_source["source_row_key"].dropna().astype(str)
            )

            if parquet_ids != audit_ids:
                raise ValueError(
                    f"{month}: canonical ticket IDs do not match"
                )

            if parquet_keys != audit_keys:
                raise ValueError(
                    f"{month}: canonical source row keys do not match"
                )

            if len(df) != canonical_count:
                raise ValueError(f"{month}: canonical count mismatch")

            if len(source) != (
                canonical_count + duplicate_count
                + quarantine_count + business_count
            ):
                raise ValueError(f"{month}: source reconciliation failed")

            timezones = df["SOURCE_TIMEZONE"].dropna().unique()
            adjustments = (
                df["TIMESTAMP_ADJUSTMENT_MINUTES"].dropna().unique()
            )

            if len(timezones) != 1 or len(adjustments) != 1:
                raise ValueError(f"{month}: inconsistent timezone metadata")

            run_id = str(uuid4())
            started_at = datetime.now()

            flags, closed_valid = make_quality_flags(df)

            fact = df.copy()
            fact["CLOSED_DATE_VALID"] = closed_valid
            fact["QUALITY_FLAGS"] = flags
            fact["BUSINESS_SLA_HOURS"] = None
            fact["HOME_SLA_HOURS"] = None
            fact["__index_level_0__"] = None
            fact = fact[FACT_COLUMNS]

            con.register("fact_import", fact)
            columns = ", ".join(FACT_COLUMNS)

            con.execute(
                f"""
                INSERT INTO fact_tickets ({columns})
                SELECT {columns} FROM fact_import
                """
            )
            con.unregister("fact_import")

            source_import = source.copy()
            source_import["ingestion_run_id"] = run_id
            source_import = source_import[
                [
                    "ingestion_run_id", "source_file",
                    "source_row_number", "ticket_id",
                    "source_row_hash", "disposition",
                    "duplicate_group_id", "is_primary_record",
                    "reason_code"
                ]
            ]

            con.register("source_import", source_import)
            con.execute("""
                INSERT INTO ticket_source_rows
                SELECT * FROM source_import
            """)
            con.unregister("source_import")

            rejected = source[
                source["disposition"] == "QUARANTINED"
            ]

            if not rejected.empty:
                rejected_import = pd.DataFrame({
                    "SOURCE_FILE": rejected["source_file"],
                    "SOURCE_ROW_NUMBER": rejected["source_row_number"],
                    "TICKET_ID": rejected["ticket_id"],
                    "SOURCE_ROW_HASH": rejected["source_row_hash"],
                    "DISPOSITION": rejected["disposition"],
                    "DUPLICATE_GROUP_ID": rejected["duplicate_group_id"],
                    "IS_PRIMARY_RECORD": rejected["is_primary_record"],
                    "REASON_CODE": rejected["reason_code"],
                    "REASON_DETAIL": rejected["reason_code"]
                })

                con.register("rejected_import", rejected_import)
                con.execute("""
                    INSERT INTO rejected_rows
                    SELECT * FROM rejected_import
                """)
                con.unregister("rejected_import")

            quality_records = []

            for position, row in enumerate(df.itertuples(index=False)):
                for flag in flags[position]:
                    quality_records.append({
                        "source_file": row.SOURCE_FILE,
                        "source_row_number": row.SOURCE_ROW_NUMBER,
                        "ticket_id": row.TICKET_ID,
                        "flag_code": flag
                    })

            if quality_records:
                quality_df = pd.DataFrame(quality_records)
                con.register("quality_import", quality_df)
                con.execute("""
                    INSERT INTO data_quality_flags
                    SELECT * FROM quality_import
                """)
                con.unregister("quality_import")

            reporting_month = datetime.strptime(
                month.title(), "%B_%Y"
            ).date().replace(day=1)

            con.execute("""
                INSERT INTO ingestion_run_log
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                run_id,
                str(source["source_file"].iloc[0]),
                reporting_month,
                str(timezones[0]),
                int(adjustments[0]),
                len(source),
                canonical_count,
                duplicate_count,
                quarantine_count,
                business_count,
                "SUCCESS",
                started_at,
                datetime.now()
            ))

            total_source += len(source)
            total_fact += canonical_count
            total_rejected += quarantine_count
            total_duplicates += duplicate_count
            total_excluded += business_count

            print(
                f"PASS: {month} | Source: {len(source)} | "
                f"Canonical: {canonical_count}"
            )

        expected_totals = (
            total_fact == EXPECTED_FACT
            and total_source == EXPECTED_SOURCE
            and total_rejected == EXPECTED_REJECTED
            and total_duplicates == EXPECTED_DUPLICATES
            and total_excluded == EXPECTED_EXCLUDED
            and len(all_source_keys) == EXPECTED_SOURCE
            and len(all_ticket_ids) == EXPECTED_FACT
        )

        if not expected_totals:
            raise ValueError("Final source or canonical totals mismatch")

        sql_files = [
            "fact_tickets.sql",
            "dim_category.sql",
            "dim_area.sql",
            "dim_calendar.sql",
            "fact_daily_ticket_metrics.sql"
        ]

        for filename in sql_files:
            query = (SQL_DIR / filename).read_text(encoding="utf-8")
            con.execute(query)
            print(f"SUCCESS: {filename}")

        expected_tables = [
            "data_quality_flags",
            "dim_area",
            "dim_calendar",
            "dim_category",
            "fact_daily_ticket_metrics",
            "fact_tickets",
            "ingestion_run_log",
            "rejected_rows",
            "ticket_source_rows"
        ]

        actual_tables = {
            row[0] for row in con.execute("""
                SELECT table_name
                FROM information_schema.tables
                WHERE table_schema = 'main'
            """).fetchall()
        }

        if not set(expected_tables).issubset(actual_tables):
            raise ValueError("One or more expected tables are missing")

        con.execute("COMMIT")

        print("\nCLEAN REBUILD SUCCESSFUL")

        for table in expected_tables:
            count = con.execute(
                f"SELECT COUNT(*) FROM {table}"
            ).fetchone()[0]
            print(f"{table}: {count}")

    except Exception:
        con.execute("ROLLBACK")
        print("\nREBUILD FAILED. Transaction rolled back.")
        raise

    finally:
        con.close()


if __name__ == "__main__":
    main()
