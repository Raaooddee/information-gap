-- Premier League matches the benchmark cannot cover.
SELECT source, start_year, count(*) AS missing FROM odds
WHERE division = 'E0' AND h IS NULL
  AND start_year >= CASE source WHEN 'early' THEN 2005 WHEN 'b365' THEN 2002
                                WHEN 'pin_close' THEN 2012 ELSE 2019 END
GROUP BY ALL ORDER BY ALL
