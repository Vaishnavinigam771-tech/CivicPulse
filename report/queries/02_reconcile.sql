SELECT coalesce(set_aside,'LOADED') AS outcome, count(*) AS n FROM rows_checked GROUP BY 1 ORDER BY n DESC;
