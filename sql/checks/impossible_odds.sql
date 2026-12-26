-- Decimal odds must exceed 1. Implied probabilities should add to a little over 100%.
SELECT match_id, source, h, d, a, round(1/h + 1/d + 1/a, 3) AS total
FROM odds
WHERE least(h, d, a) <= 1
   OR (h IS NULL OR d IS NULL OR a IS NULL) AND coalesce(h, d, a) IS NOT NULL
   OR 1/h + 1/d + 1/a NOT BETWEEN 1.0 AND 1.2
