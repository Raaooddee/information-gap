-- One typed row per match. Text that will not convert becomes NULL and is caught by the checks.
CREATE OR REPLACE TABLE matches AS
SELECT
    division || '-' || start_year || '-' || HomeTeam || '-' || AwayTeam AS match_id,
    division,
    start_year,
    -- Two-digit and four-digit years both appear, depending on the season.
    CASE WHEN length(Date) = 10 THEN try_strptime(Date, '%d/%m/%Y')
         ELSE try_strptime(Date, '%d/%m/%y') END::DATE AS match_date,
    try_cast(Time AS TIME) AS kickoff_uk,
    HomeTeam AS home,
    AwayTeam AS away,
    try_cast(FTHG AS INT) AS home_goals,
    try_cast(FTAG AS INT) AS away_goals,
    FTR AS result,
    -- Known only after the match: usable for later matches, never for this one.
    try_cast(HS AS INT) AS home_shots,
    try_cast("AS" AS INT) AS away_shots,
    try_cast(HST AS INT) AS home_sot,
    try_cast(AST AS INT) AS away_sot,
    try_cast(HC AS INT) AS home_corners,
    try_cast(AC AS INT) AS away_corners,
    try_cast(HR AS INT) AS home_reds,
    try_cast(AR AS INT) AS away_reds,
    -- Average odds collected days before the match (Betbrain until 2018/19, then the site's own).
    try_cast(coalesce(AvgH, BbAvH) AS DOUBLE) AS early_h,
    try_cast(coalesce(AvgD, BbAvD) AS DOUBLE) AS early_d,
    try_cast(coalesce(AvgA, BbAvA) AS DOUBLE) AS early_a,
    -- Average odds at kickoff, from 2019/20.
    try_cast(AvgCH AS DOUBLE) AS close_h,
    try_cast(AvgCD AS DOUBLE) AS close_d,
    try_cast(AvgCA AS DOUBLE) AS close_a,
    try_cast(B365H AS DOUBLE) AS b365_h,
    try_cast(B365D AS DOUBLE) AS b365_d,
    try_cast(B365A AS DOUBLE) AS b365_a,
    try_cast(B365CH AS DOUBLE) AS b365_close_h,
    try_cast(B365CD AS DOUBLE) AS b365_close_d,
    try_cast(B365CA AS DOUBLE) AS b365_close_a,
    -- Pinnacle at kickoff. The source says these are unreliable from 23 July 2025.
    try_cast(PSCH AS DOUBLE) AS pin_close_h,
    try_cast(PSCD AS DOUBLE) AS pin_close_d,
    try_cast(PSCA AS DOUBLE) AS pin_close_a
FROM raw_matches;

-- Values we know are wrong in the source become missing. Any new impossible value fails a check.
UPDATE matches SET b365_h = NULL, b365_d = NULL, b365_a = NULL
WHERE match_id IN (SELECT match_id FROM known_issues WHERE what = 'b365');
UPDATE matches SET pin_close_h = NULL, pin_close_d = NULL, pin_close_a = NULL
WHERE match_id IN (SELECT match_id FROM known_issues WHERE what = 'pin_close');
UPDATE matches SET home_shots = NULL, away_shots = NULL, home_sot = NULL, away_sot = NULL
WHERE match_id IN (SELECT match_id FROM known_issues WHERE what = 'stats');

-- Every set of odds in one long table, so each check and margin method is written once.
CREATE OR REPLACE VIEW odds AS
SELECT match_id, division, start_year, 'early' AS source, early_h AS h, early_d AS d, early_a AS a FROM matches
UNION ALL SELECT match_id, division, start_year, 'close', close_h, close_d, close_a FROM matches
UNION ALL SELECT match_id, division, start_year, 'b365', b365_h, b365_d, b365_a FROM matches
UNION ALL SELECT match_id, division, start_year, 'b365_close', b365_close_h, b365_close_d, b365_close_a FROM matches
UNION ALL SELECT match_id, division, start_year, 'pin_close', pin_close_h, pin_close_d, pin_close_a FROM matches;
