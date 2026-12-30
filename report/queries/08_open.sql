WITH o AS (SELECT date_diff('day', created, (SELECT max(created) FROM tickets)) AS age FROM tickets WHERE state NOT IN ('CLOSED','RESOLVED'))
SELECT CASE WHEN age<=7 THEN '0 to 7 days' WHEN age<=30 THEN '8 to 30 days' WHEN age<=90 THEN '31 to 90 days' ELSE 'Over 90 days' END AS band,
 count(*) AS n FROM o GROUP BY 1 ORDER BY min(age);
