"""Tests for the outage flag (client rule, 22 Dec): outage ticket = created inside the NOC window, same area,
start to end inclusive. Run: pytest tests/test_outage.py -v"""
import pandas as pd
import pytest

from src.export_dashboard_data import summarise
from src.outage import flag_outage_tickets, read_log


def log_file(tmp_path, rows, header="area,start,end"):
    p = tmp_path / "log.csv"
    p.write_text(header + "\n" + "\n".join(rows) + "\n")
    return p


def tickets(rows):
    return pd.DataFrame(rows, columns=["CREATED_DATE", "area"]).assign(CREATED_DATE=lambda d: pd.to_datetime(d.CREATED_DATE))


def test_window_is_inclusive_and_area_specific(tmp_path):
    log = read_log(log_file(tmp_path, ["Cherthala,2025-11-05 10:00,2025-11-05 12:00"]))
    t = tickets([("2025-11-05 10:00", "CHERTHALA"),   # exactly at start -> outage
                 ("2025-11-05 11:00", "CHERTHALA"),   # inside -> outage
                 ("2025-11-05 12:00", "CHERTHALA"),   # exactly at end -> outage
                 ("2025-11-05 12:01", "CHERTHALA"),   # after the outage ends -> NOT outage
                 ("2025-11-05 09:59", "CHERTHALA"),   # before -> NOT outage
                 ("2025-11-05 11:00", "ALUVA")])      # other area -> NOT outage
    assert flag_outage_tickets(t.CREATED_DATE, t.area, log).tolist() == [True, True, True, False, False, False]


def test_utc_log_is_moved_to_ist(tmp_path):
    log = read_log(log_file(tmp_path, ["ALUVA,2026-10-05 04:30,2026-10-05 06:30"]), tz="UTC")
    assert log.start[0] == pd.Timestamp("2026-10-05 10:00") and log.end[0] == pd.Timestamp("2026-10-05 12:00")


def test_bad_log_is_rejected(tmp_path):
    with pytest.raises(ValueError):
        read_log(log_file(tmp_path, ["ALUVA,2026-10-05 12:00,2026-10-05 10:00"]))        # end before start
    with pytest.raises(ValueError):
        read_log(log_file(tmp_path, ["ALUVA,2026-10-05 10:00"], header="area,start"))    # missing column


def test_with_equals_without_plus_outage(tmp_path):
    log = read_log(log_file(tmp_path, ["CHERTHALA,2025-11-05 10:00,2025-11-05 12:00"]))
    t = pd.DataFrame({
        "CREATED_DATE": pd.to_datetime(["2025-11-05 10:30", "2025-11-05 13:00", "2025-11-06 09:00"]),
        "CLOSED_DATE": pd.to_datetime(["2025-11-05 18:00", "2025-11-06 10:00", None]),
        "area": ["CHERTHALA"] * 3, "issue_group": ["CONNECTIVITY"] * 3, "issue": ["NO INTERNET"] * 3,
        "IS_RESOLVED": [True, False, False], "STATE_NORMALIZED": ["RESOLVED", "CLOSED", "OPEN"],
        "IS_SLA_ELIGIBLE": [True, True, True], "RESOLUTION_HOURS": [7.5, None, None], "SLA_TARGET_HOURS": [24.0] * 3})
    s = summarise(t, log)
    total, out, rest = s[["opened", "done", "sla_met"]].sum(), s[s.outage == 1][["opened", "done", "sla_met"]].sum(), s[s.outage == 0][["opened", "done", "sla_met"]].sum()
    assert (total == out + rest).all()
    assert int(out.opened) == 1 and int(rest.opened) == 2        # only the ticket created at 10:30 is an outage ticket
    assert int(summarise(t, None).opened.sum()) == 3             # no log -> nothing flagged, same totals
