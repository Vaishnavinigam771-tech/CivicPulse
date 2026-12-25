
import unittest
import pandas as pd
from measures import (
    calculate_volume,
    calculate_median_time_to_close,
    calculate_90th_percentile_time_to_close,
    calculate_open_backlog,
    calculate_share_closed_within_sla,
)


class TestCivicPulseMeasures(unittest.TestCase):

    # TEST 1: Ticket Volume
    def test_volume(self):
        tickets = pd.DataFrame({
            "DISPOSITION": [
                "CANONICAL_LOADED",
                "CANONICAL_LOADED",
                "CANONICAL_LOADED",
                "QUARANTINED",
                "EXCLUDED",
            ]
        })

        result = calculate_volume(tickets)

        self.assertEqual(result, 3)

    # TEST 2: Median Time to Close
    def test_median_time_to_close(self):
        tickets = pd.DataFrame({
            "DISPOSITION": ["CANONICAL_LOADED"] * 5,
            "IS_ANALYSIS_ELIGIBLE": [True] * 5,
            "IS_RESOLVED": [True] * 5,
            "CREATED_DATE": pd.to_datetime([
                "2026-01-01 00:00",
                "2026-01-01 00:00",
                "2026-01-01 00:00",
                "2026-01-01 00:00",
                "2026-01-01 00:00",
            ]),
            "RESOLVED_DATE": pd.to_datetime([
                "2026-01-01 02:00",
                "2026-01-01 04:00",
                "2026-01-01 06:00",
                "2026-01-01 08:00",
                "2026-01-01 10:00",
            ]),
        })

        result = calculate_median_time_to_close(tickets)

        self.assertEqual(result, 6.0)

    # TEST 3: 90th Percentile Time to Close
    def test_90th_percentile_time_to_close(self):
        tickets = pd.DataFrame({
            "DISPOSITION": ["CANONICAL_LOADED"] * 10,
            "IS_ANALYSIS_ELIGIBLE": [True] * 10,
            "IS_RESOLVED": [True] * 10,
            "CREATED_DATE": pd.to_datetime(
                ["2026-01-01 00:00"] * 10
            ),
            "RESOLVED_DATE": pd.to_datetime([
                f"2026-01-01 {hour:02d}:00"
                for hour in range(1, 11)
            ]),
        })

        result = calculate_90th_percentile_time_to_close(tickets)

        self.assertAlmostEqual(result, 9.1)

    # TEST 4: Open Backlog
    def test_open_backlog(self):
        tickets = pd.DataFrame({
            "DISPOSITION": ["CANONICAL_LOADED"] * 4,
            "CREATED_DATE": pd.to_datetime([
                "2026-01-01 09:00",
                "2026-01-01 10:00",
                "2026-01-01 11:00",
                "2026-01-01 18:00",
            ]),
            "RESOLVED_DATE": pd.to_datetime([
                "2026-01-01 11:00",  # Resolved before cutoff
                "2026-01-01 18:00",  # Resolved after cutoff
                None,                # Still unresolved
                None,                # Created after cutoff
            ]),
        })

        cutoff = "2026-01-01 17:00"

        result = calculate_open_backlog(tickets, cutoff)

        self.assertEqual(result, 2)

    # TEST 5: Share Closed Within SLA
    def test_share_closed_within_sla(self):
        tickets = pd.DataFrame({
            "DISPOSITION": ["CANONICAL_LOADED"] * 5,
            "IS_SLA_ELIGIBLE": [True] * 5,
            "SLA_TARGET_HOURS": [24, 24, 24, 24, 4],
            "CREATED_DATE": pd.to_datetime([
                "2026-01-01 00:00",  # T1
                "2026-01-01 00:00",  # T2
                "2026-01-01 00:00",  # T3
                "2026-01-02 12:00",  # T4
                "2026-01-01 00:00",  # T5
            ]),
            "RESOLVED_DATE": pd.to_datetime([
                "2026-01-01 10:00",  # T1: Within SLA
                "2026-01-02 06:00",  # T2: Breached SLA
                None,                # T3: Overdue and unresolved
                None,                # T4: Still within SLA
                "2026-01-01 02:00",  # T5: Within SLA
            ]),
        })

        cutoff = "2026-01-03 00:00"

        result = calculate_share_closed_within_sla(
            tickets, cutoff
        )

        self.assertEqual(result, 50.0)


if __name__ == "__main__":
    unittest.main(verbosity=2)