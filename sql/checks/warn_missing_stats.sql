SELECT division, start_year, count(*) AS missing FROM matches
WHERE home_sot IS NULL OR away_sot IS NULL GROUP BY ALL ORDER BY ALL
