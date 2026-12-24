-- This table stores standardized support issue categories.
-- Grain: One row represents one unique issue category.

CREATE OR REPLACE TABLE dim_area AS
SELECT
    ROW_NUMBER() OVER (ORDER BY AREA_STANDARDIZED) AS AREA_ID,
    AREA_STANDARDIZED AS AREA_NAME
FROM (
    SELECT DISTINCT AREA_STANDARDIZED
    FROM fact_tickets
    WHERE AREA_STANDARDIZED IS NOT NULL
);

