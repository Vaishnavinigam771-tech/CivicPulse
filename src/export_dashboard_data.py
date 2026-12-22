"""Export totals for the dashboard from the DuckDB database.
Run from the repo root:
    python -m src.export_dashboard_data [--db data/civicpulse_v3.duckdb] [--outage-log path.csv] [--log-tz IST|UTC]
Writes dashboard_data/ticket_summary.csv: counts by date, area, issue group, issue and outage flag.
It holds NO customer IDs, ticket IDs, names or phones, so it is safe to publish with the app.
With --outage-log (columns area,start,end) tickets created inside an outage window get outage = 1."""
import argparse
from pathlib import Path

import duckdb
import pandas as pd

from src.outage import flag_outage_tickets, read_log

SQL = """
SELECT CREATED_DATE, CLOSED_DATE, AREA_STANDARDIZED AS area, ISSUE_GROUP AS issue_group,
       ISSUE_NORMALIZED AS issue, IS_RESOLVED, STATE_NORMALIZED, IS_SLA_ELIGIBLE, RESOLUTION_HOURS, SLA_TARGET_HOURS
FROM fact_tickets WHERE DISPOSITION = 'CANONICAL_LOADED'
"""
KEYS = ["date", "area", "issue_group", "issue", "outage"]


def summarise(t, log=None):
    t = t.copy()
    t["outage"] = flag_outage_tickets(t.CREATED_DATE, t.area, log).astype(int) if log is not None else 0
    resolved = t.IS_RESOLVED.fillna(False).astype(bool)
    elig = t.IS_SLA_ELIGIBLE.fillna(False).astype(bool) & resolved
    t["opened"] = 1
    t["sla_eligible"] = elig.astype(int)
    t["sla_met"] = (elig & (t.RESOLUTION_HOURS <= t.SLA_TARGET_HOURS)).astype(int)
    opened = t.assign(date=t.CREATED_DATE.dt.normalize()).groupby(KEYS)[["opened", "sla_eligible", "sla_met"]].sum()
    fin = t[(resolved | (t.STATE_NORMALIZED == "CLOSED")) & t.CLOSED_DATE.notna()]
    done = fin.assign(date=fin.CLOSED_DATE.dt.normalize(), done=1).groupby(KEYS)[["done"]].sum()
    out = opened.join(done, how="outer").fillna(0).astype(int).reset_index()
    return out[["date", "area", "issue_group", "issue", "outage", "opened", "done", "sla_eligible", "sla_met"]] \
        .sort_values(KEYS).reset_index(drop=True)


def export(db="data/civicpulse_v3.duckdb", out="dashboard_data/ticket_summary.csv", outage_log=None, log_tz="IST"):
    if not Path(db).exists():
        raise SystemExit(f"database not found: {db} (run python run_pipeline.py first)")
    con = duckdb.connect(db, read_only=True)
    try:
        t = con.execute(SQL).df()
    finally:
        con.close()
    log = read_log(outage_log, log_tz) if outage_log else None
    df = summarise(t, log)
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out, index=False)
    n_out = int(df[df.outage == 1].opened.sum())
    print(f"wrote {out}: {len(df)} rows, {int(df.opened.sum())} tickets opened, {n_out} outage tickets")
    return df


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default="data/civicpulse_v3.duckdb")
    ap.add_argument("--out", default="dashboard_data/ticket_summary.csv")
    ap.add_argument("--outage-log", default=None)
    ap.add_argument("--log-tz", default="IST", choices=["IST", "UTC"])
    a = ap.parse_args()
    export(a.db, a.out, a.outage_log, a.log_tz)
