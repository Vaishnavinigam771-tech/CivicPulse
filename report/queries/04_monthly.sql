SELECT strftime(created,'%Y-%m') AS month, count(*) AS tickets, sum(is_repeat::INT) AS repeats, avg(is_repeat::INT) AS rate
FROM faults GROUP BY 1 ORDER BY 1;
