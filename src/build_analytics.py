
import duckdb
from pathlib import Path

def build_analytics(db_path="data/civicpulse_v2.duckdb"):
    sql_dir = Path("sql")

    sql_files = [
        "fact_tickets.sql",
        "dim_category.sql",
        "dim_area.sql",
        "dim_calendar.sql",
        "fact_daily_ticket_metrics.sql"
    ]

    con = duckdb.connect(db_path)

    try:
        for file_name in sql_files:
            sql_query = (sql_dir / file_name).read_text(encoding="utf-8")
            con.execute(sql_query)
            print(f"SUCCESS: {file_name}")

        print("\nANALYTICAL TABLE SUMMARY")

        tables = [
            "fact_tickets",
            "dim_category",
            "dim_area",
            "dim_calendar",
            "fact_daily_ticket_metrics"
        ]

        for table in tables:
            count = con.execute(
                f"SELECT COUNT(*) FROM {table}"
            ).fetchone()[0]
            print(f"{table}: {count} rows")

    finally:
        con.close()


if __name__ == "__main__":
    build_analytics()
