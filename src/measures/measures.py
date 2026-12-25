import pandas as pd

def calculate_volume(tickets):
    canonical_tickets = tickets[
        tickets["DISPOSITION"] == "CANONICAL_LOADED"
    ]

    return len(canonical_tickets)


def calculate_median_time_to_close(tickets):
    eligible_tickets = tickets[
        (tickets["DISPOSITION"] == "CANONICAL_LOADED") &
        (tickets["IS_ANALYSIS_ELIGIBLE"] == True) &
        (tickets["IS_RESOLVED"] == True) &
        (tickets["RESOLVED_DATE"].notna())
    ].copy()

    eligible_tickets["RESOLUTION_HOURS"] = (
        eligible_tickets["RESOLVED_DATE"] -
        eligible_tickets["CREATED_DATE"]
    ).dt.total_seconds() / 3600

    valid_times = eligible_tickets[
        eligible_tickets["RESOLUTION_HOURS"] >= 0
    ]["RESOLUTION_HOURS"]

    if valid_times.empty:
        return None

    return valid_times.median()


def calculate_90th_percentile_time_to_close(tickets):
    eligible_tickets = tickets[
        (tickets["DISPOSITION"] == "CANONICAL_LOADED") &
        (tickets["IS_ANALYSIS_ELIGIBLE"] == True) &
        (tickets["IS_RESOLVED"] == True) &
        (tickets["RESOLVED_DATE"].notna())
    ].copy()

    eligible_tickets["RESOLUTION_HOURS"] = (
        eligible_tickets["RESOLVED_DATE"] -
        eligible_tickets["CREATED_DATE"]
    ).dt.total_seconds() / 3600

    valid_times = eligible_tickets[
        eligible_tickets["RESOLUTION_HOURS"] >= 0
    ]["RESOLUTION_HOURS"]

    if valid_times.empty:
        return None

    return valid_times.quantile(0.90, interpolation="linear")


def calculate_open_backlog(tickets, reporting_cutoff):
    reporting_cutoff = pd.Timestamp(reporting_cutoff)

    canonical_tickets = tickets[
        (tickets["DISPOSITION"] == "CANONICAL_LOADED") &
        (tickets["CREATED_DATE"] <= reporting_cutoff)
    ].copy()

    open_tickets = canonical_tickets[
        canonical_tickets["RESOLVED_DATE"].isna() |
        (canonical_tickets["RESOLVED_DATE"] > reporting_cutoff)
    ]

    return len(open_tickets)


def calculate_share_closed_within_sla(tickets, reporting_cutoff):
    reporting_cutoff = pd.Timestamp(reporting_cutoff)

    eligible_tickets = tickets[
        (tickets["DISPOSITION"] == "CANONICAL_LOADED") &
        (tickets["IS_SLA_ELIGIBLE"] == True) &
        (tickets["SLA_TARGET_HOURS"].notna()) &
        (tickets["CREATED_DATE"].notna()) &
        (tickets["CREATED_DATE"] <= reporting_cutoff)
    ].copy()

    # Calculate the deadline for each ticket.
    eligible_tickets["SLA_DEADLINE"] = (
        eligible_tickets["CREATED_DATE"] +
        pd.to_timedelta(
            eligible_tickets["SLA_TARGET_HOURS"], unit="h"
        )
    )

    # A ticket has a resolved outcome only if it was resolved
    # on or before the reporting cutoff.
    resolved_by_cutoff = (
        eligible_tickets["RESOLVED_DATE"].notna() &
        (eligible_tickets["RESOLVED_DATE"] <= reporting_cutoff)
    )

    # An unresolved ticket has a final SLA outcome only when
    # its SLA deadline has passed.
    overdue_unresolved = (
        eligible_tickets["RESOLVED_DATE"].isna() &
        (eligible_tickets["SLA_DEADLINE"] <= reporting_cutoff)
    )

    # Include resolved tickets and overdue unresolved tickets.
    final_outcomes = eligible_tickets[
        resolved_by_cutoff | overdue_unresolved
    ].copy()

    if final_outcomes.empty:
        return None

    # A ticket meets SLA if it was resolved by its SLA deadline.
    closed_within_sla = (
        final_outcomes["RESOLVED_DATE"].notna() &
        (
            final_outcomes["RESOLVED_DATE"] <=
            final_outcomes["SLA_DEADLINE"]
        )
    )

    return (closed_within_sla.sum() / len(final_outcomes)) * 100