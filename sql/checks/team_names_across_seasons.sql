-- Three clubs join the Premier League each year, all from the Championship.
-- A club whose spelling changes between files breaks this.
WITH clubs AS (SELECT DISTINCT division, start_year, home AS team FROM matches),
joined AS (
    SELECT c.start_year, c.team,
           EXISTS (SELECT 1 FROM clubs p WHERE p.division = 'E1' AND p.team = c.team
                   AND p.start_year = c.start_year - 1) AS from_championship
    FROM clubs c
    WHERE c.division = 'E0' AND c.start_year > (SELECT min(start_year) FROM clubs)
      AND NOT EXISTS (SELECT 1 FROM clubs p WHERE p.division = 'E0' AND p.team = c.team
                      AND p.start_year = c.start_year - 1))
SELECT start_year, count(*) AS joined, string_agg(team, ', ') AS teams
FROM joined GROUP BY 1
HAVING count(*) <> 3 OR NOT bool_and(from_championship)
