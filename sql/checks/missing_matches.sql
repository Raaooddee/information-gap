-- Every team must host every other team once per season. A misspelled name also shows up here.
WITH teams AS (SELECT DISTINCT division, start_year, home AS team FROM matches
               UNION SELECT DISTINCT division, start_year, away FROM matches)
SELECT h.division, h.start_year, h.team AS home, a.team AS away
FROM teams h JOIN teams a USING (division, start_year)
WHERE h.team <> a.team AND h.start_year NOT IN (FROM live_season)
  AND NOT EXISTS (SELECT 1 FROM matches m WHERE m.division = h.division
                  AND m.start_year = h.start_year AND m.home = h.team AND m.away = a.team)
