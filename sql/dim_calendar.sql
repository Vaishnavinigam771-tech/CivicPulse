-- One row represents one calendar date from the first ticket creation
-- date to the latest ticket creation or resolution date.

CREATE OR REPLACE TABLE dim_calendar AS
SELECT
    CAST(calendar_date AS DATE) AS CALENDAR_DATE,
    EXTRACT(YEAR FROM calendar_date) AS YEAR,
    EXTRACT(MONTH FROM calendar_date) AS MONTH,
    STRFTIME(calendar_date, '%B') AS MONTH_NAME,
    EXTRACT(DAY FROM calendar_date) AS DAY,
    STRFTIME(calendar_date, '%A') AS DAY_NAME,
    EXTRACT(DOW FROM calendar_date) AS DAY_OF_WEEK
FROM GENERATE_SERIES(
    (SELECT MIN(CAST(CREATED_DATE AS DATE)) FROM fact_tickets),
    GREATEST(
        (SELECT MAX(CAST(CREATED_DATE AS DATE)) FROM fact_tickets),
        (SELECT MAX(CAST(RESOLVED_DATE AS DATE)) FROM fact_tickets)
    ),
    INTERVAL '1 day'
) AS dates(calendar_date);
