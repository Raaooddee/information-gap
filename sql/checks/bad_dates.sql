SELECT match_id, match_date FROM matches
WHERE match_date IS NULL
   OR match_date NOT BETWEEN make_date(start_year, 8, 1) AND make_date(start_year + 1, 7, 31)
