SELECT area, count(*) AS tickets, sum(is_repeat::INT) AS repeats, avg(is_repeat::INT) AS rate,
 count(DISTINCT cust) FILTER (is_repeat) AS customers FROM faults GROUP BY 1 ORDER BY rate DESC;
