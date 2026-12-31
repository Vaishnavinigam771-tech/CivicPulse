
import duckdb
import pandas as pd
from pathlib import Path
from datetime import datetime
from uuid import uuid4

BASE = Path(r"C:\Users\Umesh\Downloads\CivicPulse-Venkaatesh (1)\CivicPulse-Venkaatesh\data")
DB_PATH = Path("data/civicpulse_v2.duckdb")
BACKUP_PATH = Path("data/civicpulse_v2_before_all_month_import.duckdb")

MONTHS = [
    "april_2026",
    "august_2026",
    "december_2025",
    "february_2026",
    "january_2026",
    "july_2026",
    "june_2026",
    "march_2026",
    "may_2026",
    "october_2026",
    "september_2026"
]

FACT_COLUMNS = [
    "TICKET_ID",
    "CREATED",
    "CLOSED",
    "ISSUE",
    "AREA",
    "STATE",
    "VIA",
    "CUST_ID",
    "PLAN",
    "SOURCE_FILE",
    "SOURCE_ROW_NUMBER",
    "ISSUE_NORMALIZED",
    "AREA_NORMALIZED",
    "STATE_NORMALIZED",
    "VIA_NORMALIZED",
    "PLAN_NORMALIZED",
    "ISSUE_GROUP",
    "PLAN_STANDARDIZED",
    "PLAN_TYPE",
    "AREA_STANDARDIZED",
    "CREATED_DATE_RAW",
    "CLOSED_DATE_RAW",
    "CREATED_DATE",
    "CLOSED_DATE",
    "SOURCE_TIMEZONE",
    "TIMESTAMP_ADJUSTMENT_MINUTES",
    "CLOSED_DATE_VALID",
    "IS_RESOLVED",
    "RESOLVED_DATE",
    "RESOLVED_AT_METHOD",
    "IS_RESOLUTION_ESTIMATED",
    "RESOLUTION_HOURS",
    "QUALITY_FLAGS",
    "SOURCE_ROW_HASH",
    "DUPLICATE_GROUP_ID",
    "IS_PRIMARY_RECORD",
    "DISPOSITION",
    "IS_ANALYSIS_ELIGIBLE",
    "IS_REPEAT_ELIGIBLE",
    "IS_SLA_ELIGIBLE",
    "BUSINESS_SLA_HOURS",
    "HOME_SLA_HOURS",
    "SLA_TARGET_HOURS",
    "__index_level_0__"
]

EXPECTED_CANONICAL = 27388
EXPECTED_SOURCE = 32208
EXPECTED_FINAL_FACT = 29557
EXPECTED_FINAL_SOURCE = 34760
EXPECTED_FINAL_REJECTED = 1532
EXPECTED_FINAL_RUNS = 23


def make_quality_flags(df):
    flags = [[] for _ in range(len(df))]

    def add_flag(mask, flag):
        mask = pd.Series(mask).fillna(False).reset_index(drop=True)

        for position, value in enumerate(mask):
            if value:
                flags[position].append(flag)

    add_flag(
        df["CUST_ID"].isna(),
        "MISSING_CUSTOMER_ID"
    )

    add_flag(
        df["PLAN_STANDARDIZED"] == "PLAN UNKNOWN",
        "PLAN_UNKNOWN"
    )

    add_flag(
        df["AREA_STANDARDIZED"] == "UNALLOCATED",
        "AREA_UNALLOCATED"
    )

    add_flag(
        df["ISSUE_GROUP"].isna() & df["ISSUE_NORMALIZED"].notna(),
        "UNMAPPED_ISSUE"
    )

    closed_valid = (
        df["CLOSED_DATE_RAW"].isna() |
        df["CLOSED_DATE"].notna()
    )

    add_flag(
        ~closed_valid,
        "INVALID_CLOSED_DATE"
    )

    add_flag(
        df["IS_RESOLVED"],
        "RESOLUTION_UNKNOWN"
    )

    return flags, closed_valid


def verify_backup():
    if not BACKUP_PATH.exists():
        raise FileNotFoundError("Pre-import backup not found")

    backup = duckdb.connect(str(BACKUP_PATH), read_only=True)

    try:
        fact_count = backup.execute(
            "SELECT COUNT(*) FROM fact_tickets"
        ).fetchone()[0]

        source_count = backup.execute(
            "SELECT COUNT(*) FROM ticket_source_rows"
        ).fetchone()[0]

        if fact_count != 2169 or source_count != 2552:
            raise ValueError("Backup counts do not match expected values")

    finally:
        backup.close()


def main():
    if not BASE.exists():
        raise FileNotFoundError(f"Source folder not found: {BASE}")

    if not DB_PATH.exists():
        raise FileNotFoundError(f"Database not found: {DB_PATH}")

    verify_backup()

    con = duckdb.connect(str(DB_PATH))

    started_at = datetime.now()
    total_source = 0
    total_canonical = 0

    try:
        initial_fact = con.execute(
            "SELECT COUNT(*) FROM fact_tickets"
        ).fetchone()[0]

        initial_source = con.execute(
            "SELECT COUNT(*) FROM ticket_source_rows"
        ).fetchone()[0]

        initial_rejected = con.execute(
            "SELECT COUNT(*) FROM rejected_rows"
        ).fetchone()[0]

        initial_runs = con.execute(
            "SELECT COUNT(*) FROM ingestion_run_log"
        ).fetchone()[0]

        if (
            initial_fact != 2169
            or initial_source != 2552
            or initial_rejected != 110
            or initial_runs != 12
        ):
            raise ValueError("Database starting counts do not match")

        con.execute("BEGIN TRANSACTION")

        for month in MONTHS:
            parquet_path = BASE / "processed" / f"{month}.parquet"
            source_path = BASE / "audit" / f"{month}_source_rows.csv"

            if not parquet_path.exists() or not source_path.exists():
                raise FileNotFoundError(
                    f"Missing files for {month}"
                )

            df = pd.read_parquet(parquet_path)
            source = pd.read_csv(source_path)

            if df.empty or source.empty:
                raise ValueError(f"{month}: empty input file")

            required_fact = set(FACT_COLUMNS) - {
                "CLOSED_DATE_VALID",
                "QUALITY_FLAGS",
                "BUSINESS_SLA_HOURS",
                "HOME_SLA_HOURS",
                "__index_level_0__"
            }

            missing_columns = required_fact - set(df.columns)

            if missing_columns:
                raise ValueError(
                    f"{month}: missing Parquet columns {missing_columns}"
                )

            required_source = {
                "source_file",
                "source_row_number",
                "ticket_id",
                "source_row_hash",
                "disposition",
                "duplicate_group_id",
                "is_primary_record",
                "reason_code"
            }

            if not required_source.issubset(source.columns):
                raise ValueError(
                    f"{month}: source audit columns missing"
                )

            source_file = str(source["source_file"].iloc[0])

            if source["source_file"].nunique() != 1:
                raise ValueError(
                    f"{month}: multiple source file names found"
                )

            existing_source = con.execute(
                """
                SELECT COUNT(*)
                FROM ticket_source_rows
                WHERE source_file = ?
                """,
                [source_file]
            ).fetchone()[0]

            if existing_source:
                raise ValueError(
                    f"{month}: source file already imported"
                )

            counts = source["disposition"].value_counts().to_dict()

            canonical_count = counts.get("CANONICAL_LOADED", 0)

            duplicate_count = (
                counts.get("DUPLICATE_SUPPRESSED", 0)
                + counts.get("DUPLICATE_COPY_SUPPRESSED", 0)
            )

            quarantine_count = counts.get("QUARANTINED", 0)
            business_count = counts.get("BUSINESS_EXCLUDED", 0)

            if len(df) != canonical_count:
                raise ValueError(
                    f"{month}: canonical row count mismatch"
                )

            if len(source) != (
                canonical_count
                + duplicate_count
                + quarantine_count
                + business_count
            ):
                raise ValueError(
                    f"{month}: source reconciliation failed"
                )

            if df["TICKET_ID"].isna().any():
                raise ValueError(
                    f"{month}: missing canonical ticket ID"
                )

            if df["TICKET_ID"].duplicated().any():
                raise ValueError(
                    f"{month}: duplicate canonical ticket IDs"
                )

            if source["source_row_number"].duplicated().any():
                raise ValueError(
                    f"{month}: duplicate source row numbers"
                )

            existing_ids = set(
                con.execute(
                    "SELECT TICKET_ID FROM fact_tickets"
                ).fetchdf()["TICKET_ID"].dropna().astype(str)
            )

            new_ids = set(
                df["TICKET_ID"].dropna().astype(str)
            )

            if existing_ids.intersection(new_ids):
                raise ValueError(
                    f"{month}: ticket IDs already exist"
                )

            timezones = df["SOURCE_TIMEZONE"].dropna().unique()
            adjustments = (
                df["TIMESTAMP_ADJUSTMENT_MINUTES"]
                .dropna()
                .unique()
            )

            if len(timezones) != 1 or len(adjustments) != 1:
                raise ValueError(
                    f"{month}: inconsistent timezone metadata"
                )

            run_id = str(uuid4())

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
                SELECT {columns}
                FROM fact_import
                """
            )

            con.unregister("fact_import")

            source_import = source.copy()
            source_import["ingestion_run_id"] = run_id

            source_import = source_import[
                [
                    "ingestion_run_id",
                    "source_file",
                    "source_row_number",
                    "ticket_id",
                    "source_row_hash",
                    "disposition",
                    "duplicate_group_id",
                    "is_primary_record",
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
            ].copy()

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

            for position, row in enumerate(
                df.itertuples(index=False)
            ):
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
                month.title(),
                "%B_%Y"
            ).date().replace(day=1)

            run_completed_at = datetime.now()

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
            """, (
                run_id,
                source_file,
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
                run_completed_at
            ))

            total_source += len(source)
            total_canonical += canonical_count

            print(
                f"PASS: {month} | "
                f"Source: {len(source)} | "
                f"Canonical: {canonical_count}"
            )

        if total_source != EXPECTED_SOURCE:
            raise ValueError(
                f"Unexpected total source rows: {total_source}"
            )

        if total_canonical != EXPECTED_CANONICAL:
            raise ValueError(
                f"Unexpected total canonical rows: {total_canonical}"
            )

        final_fact = con.execute(
            "SELECT COUNT(*) FROM fact_tickets"
        ).fetchone()[0]

        final_source = con.execute(
            "SELECT COUNT(*) FROM ticket_source_rows"
        ).fetchone()[0]

        final_rejected = con.execute(
            "SELECT COUNT(*) FROM rejected_rows"
        ).fetchone()[0]

        final_runs = con.execute(
            "SELECT COUNT(*) FROM ingestion_run_log"
        ).fetchone()[0]

        if final_fact != EXPECTED_FINAL_FACT:
            raise ValueError(
                f"Unexpected final fact count: {final_fact}"
            )

        if final_source != EXPECTED_FINAL_SOURCE:
            raise ValueError(
                f"Unexpected final source count: {final_source}"
            )

        if final_rejected != EXPECTED_FINAL_REJECTED:
            raise ValueError(
                f"Unexpected final rejected count: {final_rejected}"
            )

        if final_runs != EXPECTED_FINAL_RUNS:
            raise ValueError(
                f"Unexpected ingestion run count: {final_runs}"
            )

        con.execute("COMMIT")

        print("\nIMPORT COMPLETED SUCCESSFULLY")
        print("fact_tickets:", final_fact)
        print("ticket_source_rows:", final_source)
        print("rejected_rows:", final_rejected)
        print("ingestion_run_log:", final_runs)

    except Exception:
        con.execute("ROLLBACK")
        print("\nIMPORT FAILED. ALL TRANSACTION CHANGES ROLLED BACK.")
        raise

    finally:
        con.close()


if __name__ == "__main__":
    main()
