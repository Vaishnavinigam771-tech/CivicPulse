-- raw = every row of the 12 monthly files; names and phone numbers are never read.
-- October 2026 is logged in UTC, so 330 minutes are added. Each row gets one reason or is loaded.
CREATE OR REPLACE TABLE rows_checked AS
WITH t AS (
  SELECT *, upper(trim(ISSUE)) AS issue_raw,
    coalesce(try_strptime(CREATED,'%d-%m-%Y %H:%M'), try_strptime(CREATED,'%Y-%m-%dT%H:%M:%S'),
             try_strptime(CREATED,'%d/%m/%y %I:%M %p')) + shift AS opened,
    coalesce(try_strptime(CLOSED,'%d-%m-%Y %H:%M'), try_strptime(CLOSED,'%Y-%m-%dT%H:%M:%S'),
             try_strptime(CLOSED,'%d/%m/%y %I:%M %p')) + shift AS shut
  FROM (SELECT *, CASE WHEN src LIKE '%2026_10%' THEN INTERVAL 330 MINUTE ELSE INTERVAL 0 MINUTE END AS shift FROM raw)),
r AS (
  SELECT *, CASE WHEN issue_raw='TEST' THEN 'TEST'
                 WHEN issue_raw IN ('INSTALLATION','BILLING') THEN 'NOT_A_FAULT'
                 WHEN opened IS NULL THEN 'BAD_CREATED_DATE'
                 WHEN shut < opened THEN 'CLOSED_BEFORE_CREATED' END AS reason
  FROM t),
n AS (SELECT *, row_number() OVER (PARTITION BY TICKET_ID, reason IS NULL ORDER BY opened, src, row_no) AS copy FROM r)
SELECT *, coalesce(reason, CASE WHEN copy > 1 THEN 'DUPLICATE_TICKET_ID' END) AS set_aside FROM n;
