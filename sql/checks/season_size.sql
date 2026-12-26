SELECT division, start_year, count(*) AS matches, count(DISTINCT home) AS teams
FROM matches GROUP BY ALL
HAVING (matches, teams) <> (CASE division WHEN 'E0' THEN (380, 20) ELSE (552, 24) END)
