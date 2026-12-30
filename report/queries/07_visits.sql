-- Worst five by repeat rate among areas with 500+ tickets (short spellings have under 200).
WITH o AS (SELECT avg(is_repeat::INT) AS p FROM faults),
a AS (SELECT area, count(*) AS n, sum(is_repeat::INT) AS r FROM faults WHERE area<>'UNALLOCATED' GROUP BY 1 HAVING count(*)>=500),
w AS (SELECT * FROM a, o WHERE r/n::DOUBLE > p ORDER BY r/n::DOUBLE DESC LIMIT 5)
SELECT area, n AS tickets, r AS repeats, r/n::DOUBLE AS rate, r-(n-r)*p/(1-p) AS excess,
 0.85*(r-(n-r)*p/(1-p))/12 AS saved, 0.30*(r-p*n)/12 AS saved_low FROM w ORDER BY rate DESC;
