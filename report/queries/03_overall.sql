-- Fix-first-time uses only tickets with a full 7 days of data after them.
SELECT count(*) AS tickets, sum(is_repeat::INT) AS repeats, avg(is_repeat::INT) AS rate,
 count(*) FILTER (state IN ('CLOSED','RESOLVED') AND created <= (SELECT max(created) FROM faults) - INTERVAL 7 DAY) AS finished,
 count(*) FILTER (state IN ('CLOSED','RESOLVED') AND came_back AND created <= (SELECT max(created) FROM faults) - INTERVAL 7 DAY) AS came_back,
 max(created) AS data_date FROM faults;
