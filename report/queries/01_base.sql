-- Loaded fault tickets. Old spellings are mapped to the targets-file names (to be confirmed).
-- Same customer and group on another channel within 1 hour = one ticket.
-- Repeat = same customer and issue group, created within 7 days inclusive.
CREATE OR REPLACE TABLE tickets AS
SELECT TICKET_ID, nullif(trim(CUST_ID),'') AS cust, opened AS created, upper(trim(STATE)) AS state,
  upper(trim(VIA)) AS via, coalesce(nullif(upper(trim(AREA)),''),'UNALLOCATED') AS area,
  CASE WHEN issue_raw IN ('INTERNET DOWN','NO CONNECTIVITY') THEN 'NO INTERNET'
       WHEN issue_raw='LOS / LINK DOWN' THEN 'LINK DOWN'
       WHEN issue_raw IN ('LOW SPEED','SPEED ISSUE') THEN 'SLOW SPEED' ELSE issue_raw END AS issue
FROM rows_checked WHERE set_aside IS NULL;

CREATE OR REPLACE TABLE faults AS
WITH g AS (SELECT *, CASE WHEN issue IN ('SLOW SPEED','WIFI ISSUE') THEN 'SPEED_WIFI' ELSE 'CONNECTIVITY' END AS grp FROM tickets),
x AS (SELECT *, lag(created) OVER w AS pc, lag(via) OVER w AS pv FROM g WHERE cust IS NOT NULL
      WINDOW w AS (PARTITION BY cust, grp ORDER BY created, TICKET_ID)),
d AS (SELECT * FROM x WHERE pc IS NULL OR created > pc + INTERVAL 1 HOUR OR via = pv),
r AS (SELECT *, lag(created) OVER w AS prev, lead(created) OVER w AS nxt FROM d
      WINDOW w AS (PARTITION BY cust, grp ORDER BY created, TICKET_ID))
SELECT TICKET_ID, cust, area, issue, grp, created, state,
  coalesce(created <= prev + INTERVAL 7 DAY, FALSE) AS is_repeat,
  coalesce(nxt <= created + INTERVAL 7 DAY, FALSE) AS came_back
FROM r;
