SELECT match_id, home_shots, home_sot, away_shots, away_sot, home_reds, away_reds FROM matches
WHERE least(home_shots, away_shots, home_sot, away_sot, home_corners, away_corners,
            home_reds, away_reds) < 0
   OR home_sot > home_shots OR away_sot > away_shots
