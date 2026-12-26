SELECT match_id, count(*) AS copies FROM matches GROUP BY 1 HAVING count(*) > 1
