-- This table stores daily support ticket and service metrics.
-- Grain: One row represents one calendar date.
-- Ticket volume is based on CREATED_DATE.
-- Resolution and SLA metrics are included only where source data is available.
-- Open backlog is unavailable due to incomplete resolution data.
CREATE OR REPLACE TABLE fact_daily_ticket_metrics AS

WITH daily_created AS (
    SELECT
        CAST(CREATED_DATE AS DATE) AS METRIC_DATE,
        COUNT(*) AS TICKET_VOLUME
    FROM fact_tickets
    WHERE IS_ANALYSIS_ELIGIBLE = TRUE
      AND CREATED_DATE IS NOT NULL
    GROUP BY 1
),

daily_resolved AS (
    SELECT
        CAST(RESOLVED_DATE AS DATE) AS METRIC_DATE,
        COUNT(*) AS RESOLVED_TICKETS
    FROM fact_tickets
    WHERE IS_ANALYSIS_ELIGIBLE = TRUE
      AND IS_RESOLVED = TRUE
      AND RESOLVED_DATE IS NOT NULL
    GROUP BY 1
),

daily_sla AS (
    SELECT
        CAST(RESOLVED_DATE AS DATE) AS METRIC_DATE,
        COUNT(*) AS SLA_ELIGIBLE_TICKETS,
        SUM(
            CASE
                WHEN RESOLUTION_HOURS <= SLA_TARGET_HOURS THEN 1
                ELSE 0
            END
        ) AS SLA_MET_TICKETS
    FROM fact_tickets
    WHERE IS_ANALYSIS_ELIGIBLE = TRUE
      AND IS_SLA_ELIGIBLE = TRUE
      AND IS_RESOLVED = TRUE
      AND RESOLVED_DATE IS NOT NULL
      AND RESOLUTION_HOURS IS NOT NULL
      AND SLA_TARGET_HOURS IS NOT NULL
    GROUP BY 1
)

SELECT
    c.CALENDAR_DATE AS METRIC_DATE,
    COALESCE(dc.TICKET_VOLUME, 0) AS TICKET_VOLUME,
    dr.RESOLVED_TICKETS,
    CAST(NULL AS BIGINT) AS OPEN_BACKLOG,
    ds.SLA_ELIGIBLE_TICKETS,
    ds.SLA_MET_TICKETS,
    ROUND(
        100.0 * ds.SLA_MET_TICKETS /
        NULLIF(ds.SLA_ELIGIBLE_TICKETS, 0),
        2
    ) AS SLA_MET_PERCENTAGE
FROM dim_calendar c
LEFT JOIN daily_created dc
    ON c.CALENDAR_DATE = dc.METRIC_DATE
LEFT JOIN daily_resolved dr
    ON c.CALENDAR_DATE = dr.METRIC_DATE
LEFT JOIN daily_sla ds
    ON c.CALENDAR_DATE = ds.METRIC_DATE
ORDER BY c.CALENDAR_DATE;

