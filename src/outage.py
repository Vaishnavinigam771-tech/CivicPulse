"""NOC outage log: flag tickets created inside an outage window.
Client rule (22 Dec): a ticket is an outage ticket only if it was created inside the NOC window, in the same
area, from start to end INCLUSIVE. A ticket created after the outage ends is not an outage ticket, and repeat
chains are judged ticket by ticket.
Log file (CSV) columns: area, start, end   (any column order; area names as in the ticket files)."""
import pandas as pd

UTC_TO_IST = pd.Timedelta(minutes=330)


FORMATS = ["%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M",
           "%d-%m-%Y %H:%M", "%d-%m-%Y %H:%M:%S", "%d/%m/%Y %H:%M", "%d/%m/%Y %H:%M:%S",
           "%d/%m/%y %I:%M %p", "%d/%m/%Y %I:%M %p"]


def parse_dates(series):
    """Try each known format per value (same idea as the ticket files). Never guesses day versus month."""
    values = series.astype("string").str.strip()
    out = pd.Series(pd.NaT, index=series.index, dtype="datetime64[ns]")
    for fmt in FORMATS:
        todo = out.isna() & values.notna()
        out.loc[todo] = pd.to_datetime(values[todo], format=fmt, errors="coerce")
    return out


def read_log(path, tz="IST"):
    raw = pd.read_csv(path, dtype=str)
    cols = {c.strip().lower(): c for c in raw.columns}
    missing = [n for n in ("area", "start", "end") if n not in cols]
    if missing:
        raise ValueError(f"outage log is missing columns: {missing} (needs area, start, end)")
    log = raw.rename(columns={cols[n]: n for n in ("area", "start", "end")})[["area", "start", "end"]].copy()
    log["area"] = log.area.str.strip().str.upper()
    for c in ("start", "end"):
        log[c] = parse_dates(log[c])
    bad = log[log.start.isna() | log.end.isna() | (log.end < log.start) | log.area.isna()]
    if len(bad):
        raise ValueError(f"outage log has invalid rows (file line numbers): {[int(i) + 2 for i in bad.index]}")
    if tz.upper() == "UTC":
        log["start"], log["end"] = log.start + UTC_TO_IST, log.end + UTC_TO_IST   # ticket times are already IST
    return log.reset_index(drop=True)


def flag_outage_tickets(created, area, log):
    """True for tickets created inside a window of the same area, start and end inclusive."""
    flag = pd.Series(False, index=created.index)
    for w in log.itertuples():
        flag |= (area.str.upper() == w.area) & (created >= w.start) & (created <= w.end)
    return flag
