SELECT match_id, home_goals, away_goals, result FROM matches
WHERE home_goals IS NULL OR away_goals IS NULL OR result IS NULL
   OR home_goals < 0 OR away_goals < 0
   OR result <> CASE WHEN home_goals > away_goals THEN 'H'
                     WHEN home_goals < away_goals THEN 'A' ELSE 'D' END
