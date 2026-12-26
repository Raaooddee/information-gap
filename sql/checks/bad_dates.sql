-- The 2022/23 Championship began on 29 July because of the winter World Cup.
SELECT match_id, match_date FROM matches
WHERE match_date IS NULL
   OR match_date NOT BETWEEN make_date(start_year, 7, 25) AND make_date(start_year + 1, 7, 31)
