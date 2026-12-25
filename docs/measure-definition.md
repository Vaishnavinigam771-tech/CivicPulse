# Measure Definitions --- CivicPulse Service Analytics


## 1. Ticket Volume (R11)

**Definition:** The number of eligible fault tickets created, resolved,
and open during the reporting period. Report the three counts separately
by day, issue type, and area.

**How it is measured:**

-   **Created tickets:** Count distinct eligible tickets by their
    `CREATED` date.
-   **Resolved tickets:** Count eligible tickets whose resolution event
    falls within the reporting period. Use the resolution timestamp
    determined under Section 3, not the later automatic closure
    timestamp.
-   **Open tickets:** Count eligible tickets that have been created but
    have not reached `RESOLVED` by the end-of-day reporting cut-off.
-   Deduplicate a fault logged through two channels within one hour
    before counting it.

**Clock:** Volume is a count, not a duration measure. For the resolved
count, use the resolution event and timestamp rule in Section 3. For the
open count, assess whether the ticket had reached `RESOLVED` by the
end-of-day cut-off.

**Breakdown:** Day, issue type, and area.

## 2. Time to Resolve --- Median and 90th Percentile (R12)

**Definition:** The elapsed time, in hours, from ticket creation until
the ticket reaches `RESOLVED`. Report the median (P50) and 90th
percentile (P90) of this duration for eligible resolved tickets.

**How it is measured:**

1.  Start with the ticket's `CREATED` timestamp.

2.  Use the resolution timestamp as the stopping point. The clock stops
    at `RESOLVED`, never at the later `CLOSED` event.

3.  The supplied files contain only one closing timestamp. For
    approximately 60% of tickets, this timestamp represents automatic
    closure 48 hours after the resolution SMS.

4.  For a ticket identified as following this confirmed 48-hour
    automatic-closure pattern, subtract 48 hours from the recorded
    closing timestamp to derive the resolution timestamp. Do not
    subtract 48 hours from every ticket automatically; apply the
    adjustment only where the confirmed pattern is identified.

5.  Calculate the elapsed duration as:

    `Resolution duration (hours) = derived RESOLVED timestamp - CREATED timestamp`

6.  Calculate P50 and P90 across eligible resolved-ticket durations. P50
    is the median duration; P90 is the duration at or below which 90% of
    the eligible resolved tickets fall.

**Clock:** Starts at `CREATED`; stops at `RESOLVED` (using the derived
resolution timestamp where the 48-hour automatic-closure adjustment
applies). The clock runs 24 hours a day.

**Customer waiting:** Time spent waiting for the customer cannot be
calculated from these files. Do not subtract an estimated waiting
duration from resolution time. Report tickets whose recorded ending
state is `AWAITING CUSTOMER` separately and state that their time spent
waiting is unknown.

**Breakdown:** Reporting period, area, and issue type.

## 3. Open Ticket Backlog (R14)

**Definition:** The number of eligible tickets that have been created
but have not reached `RESOLVED` by the end of each reporting day. Show
the age of each open ticket as well as the total backlog.

**How it is measured:**

-   **Backlog count:** Count eligible tickets created on or before the
    end-of-day cut-off whose resolution event has not occurred by that
    cut-off.

-   **Ticket age:** For each ticket still unresolved at the cut-off,
    calculate:

    `Ticket age (hours) = end-of-day reporting cut-off - CREATED timestamp`

-   Keep tickets in `AWAITING CUSTOMER` in the open backlog if they have
    not reached `RESOLVED`.

-   Report tickets whose recorded ending state is `AWAITING CUSTOMER`
    separately. Their waiting duration is unknown; do not estimate it or
    remove it from ticket age.

-   Use the derived resolution timestamp described in Section 3 when
    deciding whether a ticket had been resolved by the cut-off.

**Clock:** Ticket age starts at `CREATED` and is measured to the
end-of-day reporting cut-off while the ticket remains unresolved. The
backlog clock ends for a ticket when it reaches `RESOLVED`.

**Breakdown:** Day, area, and issue type.

## 4. Share Resolved Within Allowed Time (R13)

**Definition:** The percentage of eligible resolved fault tickets whose
resolution duration is less than or equal to the allowed resolution time
for their issue type and customer plan.

**How it is measured:**

`Share within allowed time (%) = (eligible resolved tickets resolved within their allowed time / all eligible resolved tickets with a valid applicable target) × 100`

A ticket is within the allowed time when:

`Resolution duration <= allowed resolution time`

-   Obtain the allowed time from the targets file using the applicable
    issue type and plan.
-   Business plans have shorter allowed times than home plans, as
    specified in the BRD and targets file.
-   Use the resolution duration defined in Section 3, including the
    48-hour automatic-closure adjustment where applicable.
-   Include only eligible resolved tickets with a valid applicable
    target in the denominator. Do not classify open tickets as either
    within or outside the target.
-   Identify tickets with no valid matching target separately; do not
    invent or assume a target.
-   Customer waiting time is unknown from these files. Do not subtract
    an estimated waiting duration from the SLA duration.

**Clock:** Starts at `CREATED`; stops at `RESOLVED` using the timestamp
rule in Section 3. Runs 24 hours a day. Compare that duration with the
allowed time for the ticket's issue type and plan.

**Breakdown:** Reporting month, area, issue type, and plan.

## 5. Repeat Complaints (R15)

**Definition:** A ticket is a repeat when the same customer, identified
by `CUST_ID`, creates another ticket for the same agreed fault group
within seven calendar days, inclusive, of the earlier ticket's creation
date.

**How it is measured:**

-   Match tickets using the same non-blank `CUST_ID`.

-   Compare the tickets' creation dates, not their resolution or closure
    dates.

-   The later ticket is a repeat when it is created within the seven-day
    inclusive window after an earlier ticket for the same customer and
    fault group.

-   Use the following two agreed fault groups for repeat matching:

      -----------------------------------------------------------------------
      Fault group                         Issue types
      ----------------------------------- -----------------------------------
      Connectivity                        `NO INTERNET`, `LINK DOWN`,
                                          `ONT FAULT`,
                                          `FREQUENT DISCONNECTION`

      Speed / Wi-Fi                       `SLOW SPEED`, `WIFI ISSUE`
      -----------------------------------------------------------------------

-   Apply the corresponding old issue names to tickets created before
    February 2026, using the agreed old-to-new issue mapping. Do not
    assume an old name belongs to a group unless the mapping supports
    it.

-   Tickets without a customer ID cannot be matched reliably for
    repeats. Exclude them from repeat identification and disclose this
    limitation.

-   Do not confuse a repeat complaint with a duplicate ticket logged
    through two channels within one hour; deduplicate those records
    under the common rules first.

**Clock:** The repeat window starts from the earlier ticket's creation
date and runs for seven calendar days, inclusive. The comparison uses
creation dates.

**Breakdown:** Area, fault group / issue type, and month. Also report
the number of customers affected, identified by customer ID only.

## 6. First-Time Resolution (FTR) (R16)

**Definition:** The percentage of eligible resolved tickets that are not
followed by a repeat ticket from the same customer for the same agreed
fault group within the seven-calendar-day inclusive repeat window.

**How it is measured:**

`FTR (%) = (eligible resolved tickets not followed by a repeat / all eligible resolved tickets eligible for repeat assessment) × 100`

-   Determine repeat status using the customer ID, the two agreed fault
    groups, and the seven-calendar-day inclusive creation-date window
    defined in Section 6.
-   A resolved ticket is counted as first-time resolved only when no
    qualifying repeat ticket is created within its complete seven-day
    follow-up window.
-   Exclude tickets without a customer ID from the repeat-based FTR
    calculation because their repeat status cannot be established
    reliably. Disclose their count separately.
-   Assign the ticket to the area and month in which the original ticket
    was created.
-   A month's FTR becomes **final only after the 7th day of the
    following month**, once the seven-day follow-up window for tickets
    created at the end of the reporting month has completed.
-   Before that point, label the month's FTR **provisional**. It may
    change when qualifying repeat tickets are received during the
    remaining follow-up window.

**Clock:** The repeat-assessment window starts on the original ticket's
creation date and runs for seven calendar days, inclusive. The FTR
result for a month is final only after the 7th day of the following
month.

**Breakdown:** Area and month.

## 7.Customer Waiting Time (R20)

**Definition:** Identify and report tickets whose recorded ending state
is `AWAITING CUSTOMER`. The supplied files do not contain the historical
status-change timestamps needed to calculate how long a ticket spent
waiting for the customer; therefore, customer waiting time is unknown
and must not be estimated.

**How it is measured:**

-   Count tickets whose recorded state is `AWAITING CUSTOMER` and report
    them separately.
-   Do not present the ticket's entire age or creation-to-closing
    duration as customer waiting time.
-   Do not subtract any assumed waiting duration from time to resolve or
    from the allowed-time calculation.
-   State clearly in the dashboard and report: **"Time spent waiting for
    the customer cannot be determined from the supplied files."**

**Clock:** Customer waiting-time start and end timestamps are
unavailable, so no waiting duration can be calculated.

**Breakdown:** Area, issue type, and reporting period, where the
available data supports the breakdown.

# Three Figures for Client Review

### 1. Total Resolved Tickets (R11 – Volume)
The total number of eligible fault tickets that reached RESOLVED status during the selected reporting period, grouped by area and issue type. Tickets are counted using their resolution date.

### 2. Median and 90th Percentile Resolution Time (R12)
The median (P50) and 90th percentile (P90) of elapsed hours between ticket creation and resolution. The clock stops at RESOLVED, with 48 hours subtracted from the recorded closing timestamp where the confirmed automatic-closure pattern applies.

### 3. First-Time Resolution Rate (R16)
The percentage of eligible resolved tickets that are not followed by another complaint from the same customer for the same fault group within seven calendar days. Monthly results remain provisional until the 7th of the following month and become final afterwards.

# Reporting and interpretation notes

-   Calculate each measure once in the central measure layer and reuse
    it in the dashboard and monthly report.
-   Keep the resolution-time definition consistent across the median,
    P90, and share-within-allowed-time measures.
-   Distinguish `RESOLVED` from `CLOSED`. A later automatic closure must
    not add 48 hours to resolution duration where the confirmed
    automatic-closure pattern applies.
-   Display `AWAITING CUSTOMER` ticket counts separately and disclose
    that customer waiting duration is unknown.
-   Mark monthly FTR as provisional until the seven-day follow-up window
    has completed after the month ends; mark it final only after the 7th
    of the following month.
-   Retain auditable records of timestamp adjustments, exclusions,
    deduplication, and issue-name mapping so that reported figures can
    be reproduced.

# Source and confirmation traceability

This document is based on the Tarang Broadband Service Analytics
Platform BRD v1.0:

-   **Section 7.4:** R11--R14, ticket volume, time to resolve, share
    within allowed time, and open backlog.
-   **Section 7.5:** R15--R18, repeat complaints and first-time
    resolution.
-   **Section 7.6:** R19--R21, allowed resolution time, customer
    waiting, and overdue tickets.
-   **Section 11:** agreed business rules, including ticket-month
    assignment, continuous clock, seven-day inclusive repeat window,
    exclusions, deduplication, and reporting conventions.
-   **Section 15:** open points 1--4, now addressed by the client
    confirmations recorded below.

**Client confirmations incorporated:**

1.  Resolution time stops at `RESOLVED`, not `CLOSED`. Where the
    confirmed 48-hour automatic-closure pattern applies, subtract 48
    hours from the recorded closing timestamp to derive the resolution
    timestamp.
2.  Repeat matching uses two fault groups: Connectivity (`NO INTERNET`,
    `LINK DOWN`, `ONT FAULT`, `FREQUENT DISCONNECTION`) and Speed /
    Wi-Fi (`SLOW SPEED`, `WIFI ISSUE`). Old issue names before February
    use the corresponding old-to-new mapping.
3.  Customer waiting duration cannot be measured from these files.
    Report tickets ending in `AWAITING CUSTOMER` separately and state
    that waiting time is unknown.
4.  Monthly FTR is final only after the 7th of the following month.
    Before then, label it provisional.
