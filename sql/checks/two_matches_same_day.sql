SELECT team, match_date, count(*) AS n FROM team_matches GROUP BY 1, 2 HAVING count(*) > 1
