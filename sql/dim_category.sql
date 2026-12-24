-- One row represents one standardized issue category.
-- One row represents one unique standardized issue category.

CREATE OR REPLACE TABLE dim_category AS
SELECT
    ROW_NUMBER() OVER (ORDER BY ISSUE_GROUP) AS CATEGORY_ID,
    ISSUE_GROUP AS CATEGORY_NAME
FROM (
    SELECT DISTINCT ISSUE_GROUP
    FROM fact_tickets
    WHERE ISSUE_GROUP IS NOT NULL
);