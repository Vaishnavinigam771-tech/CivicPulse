-- First-time resolution = resolved or closed tickets not followed by a repeat, by area and created month.
-- Tickets without a full 7 days of data after them are left out.
SELECT area, strftime(created,'%Y-%m') AS month, count(*) AS finished,
       sum((NOT came_back)::INT) AS fixed_first_time, avg((NOT came_back)::INT) AS ftr
FROM faults
WHERE state IN ('CLOSED','RESOLVED') AND created <= (SELECT max(created) FROM faults) - INTERVAL 7 DAY
GROUP BY 1,2 ORDER BY 1,2;
