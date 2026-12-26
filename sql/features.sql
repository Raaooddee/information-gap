-- What was known about each team BEFORE each match.
-- Every window ends at "1 PRECEDING", so a match never sees itself or anything later.
-- A team never plays twice on one day (checked), so row order equals time order within a team.
CREATE OR REPLACE VIEW team_matches AS
SELECT match_id, division, start_year, match_date, home AS team, TRUE AS at_home,
       home_goals AS goals_for, away_goals AS goals_against,
       home_sot AS sot_for, away_sot AS sot_against,
       CASE result WHEN 'H' THEN 3 WHEN 'D' THEN 1 WHEN 'A' THEN 0 END AS points
FROM matches
UNION ALL
SELECT match_id, division, start_year, match_date, away, FALSE,
       away_goals, home_goals, away_sot, home_sot,
       CASE result WHEN 'A' THEN 3 WHEN 'D' THEN 1 WHEN 'H' THEN 0 END
FROM matches;

CREATE OR REPLACE VIEW team_history AS
SELECT
    match_id, team, at_home,
    avg(points) OVER last10 AS points10,
    avg(goals_for) OVER last10 AS goals_for10,
    avg(goals_against) OVER last10 AS goals_against10,
    avg(sot_for) OVER last10 AS sot_for10,
    avg(sot_against) OVER last10 AS sot_against10,
    match_date - lag(match_date) OVER (PARTITION BY team ORDER BY match_date) AS rest_days,
    count(*) OVER (PARTITION BY team, start_year ORDER BY match_date
                   ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING) AS played_this_season
FROM team_matches
WINDOW last10 AS (PARTITION BY team ORDER BY match_date ROWS BETWEEN 10 PRECEDING AND 1 PRECEDING);

-- Who is in the division is public before a season starts. NULL in the first season we have.
CREATE OR REPLACE VIEW promoted AS
SELECT DISTINCT
    t.start_year, t.team,
    CASE WHEN t.start_year > (SELECT min(start_year) FROM team_matches)
         THEN NOT EXISTS (SELECT 1 FROM team_matches p WHERE p.division = 'E0'
                          AND p.team = t.team AND p.start_year = t.start_year - 1) END AS is_promoted
FROM team_matches t
WHERE t.division = 'E0';

-- One row per Premier League match. No odds in here: the main model must not see the market.
CREATE OR REPLACE VIEW features AS
SELECT
    m.match_id, m.start_year, m.match_date,
    h.points10 AS home_points10, a.points10 AS away_points10,
    h.goals_for10 AS home_goals_for10, a.goals_for10 AS away_goals_for10,
    h.goals_against10 AS home_goals_against10, a.goals_against10 AS away_goals_against10,
    h.sot_for10 AS home_sot_for10, a.sot_for10 AS away_sot_for10,
    h.sot_against10 AS home_sot_against10, a.sot_against10 AS away_sot_against10,
    h.rest_days AS home_rest_days, a.rest_days AS away_rest_days,
    h.played_this_season AS home_played, a.played_this_season AS away_played,
    ph.is_promoted AS home_promoted, pa.is_promoted AS away_promoted
FROM matches m
JOIN team_history h ON h.match_id = m.match_id AND h.at_home
JOIN team_history a ON a.match_id = m.match_id AND NOT a.at_home
JOIN promoted ph ON ph.start_year = m.start_year AND ph.team = m.home
JOIN promoted pa ON pa.start_year = m.start_year AND pa.team = m.away
WHERE m.division = 'E0';
