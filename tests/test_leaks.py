"""Proof that features use only what was known before the match day."""

import numpy as np
import pytest
from pandas.testing import assert_frame_equal

from gap import DB
from gap.build import build
from gap.final import ELO, FEATURES, SHOTS
from gap.signals import feature_table, load_matches, logistic, premier_rows, season_forward

CUTOFFS = ["2019-10-03", "2020-03-12", "2020-08-08", "2021-01-09", "2022-02-06"]
REWRITE_FUTURE = """
    UPDATE matches SET
        home_goals = 9 - home_goals, away_goals = away_goals + 3,
        result = CASE result WHEN 'H' THEN 'A' ELSE 'H' END,
        home_shots = home_shots + 50, away_shots = 0,
        home_sot = home_sot + 40, away_sot = 0,
        home_corners = 99, away_corners = 0, home_reds = 5, away_reds = 5,
        early_h = 50, close_h = 50, b365_h = 50, b365_close_h = 50, pin_close_h = 50
    WHERE match_date >= ?"""


def features_until(con, cutoff, view="features"):
    query = f"SELECT * FROM {view} WHERE match_date <= ? ORDER BY match_id"
    return con.execute(query, [cutoff]).df()


def assert_future_is_invisible(con, cutoff, view="features"):
    before = features_until(con, cutoff, view)
    # Without a match on the cutoff day, a match seeing its own result would go unnoticed.
    assert (before["match_date"] == cutoff).any()
    con.execute(REWRITE_FUTURE, [cutoff])
    assert_frame_equal(before, features_until(con, cutoff, view))


@pytest.mark.parametrize("cutoff", CUTOFFS)
def test_rewriting_the_future_changes_nothing(con, cutoff):
    """Includes matches ON the cutoff day, whose own results are rewritten."""
    assert_future_is_invisible(con, cutoff)


def test_deleting_the_future_changes_nothing(con):
    cutoff = CUTOFFS[1]
    before = features_until(con, cutoff)
    con.execute("DELETE FROM matches WHERE match_date > ?", [cutoff])
    assert_frame_equal(before, features_until(con, cutoff))


def test_rewriting_the_past_does_change_features(con):
    """Guards against the tests above passing because features ignore results entirely."""
    before = features_until(con, "2022-12-31")
    con.execute(REWRITE_FUTURE, ["2020-01-01"])
    after = features_until(con, "2022-12-31")
    for column in ["home_points10", "home_goals_for10", "away_goals_against10", "away_sot_for10"]:
        assert not before[column].equals(after[column]), column


def test_a_planted_leak_is_caught(con):
    """The same check must fail for a window that includes the current match."""
    con.execute("""CREATE VIEW leaky AS SELECT match_id, match_date, team, avg(goals_for) OVER (
        PARTITION BY team ORDER BY match_date ROWS BETWEEN 10 PRECEDING AND CURRENT ROW) AS x
        FROM team_matches""")
    with pytest.raises(AssertionError):
        cutoff = CUTOFFS[1]
        query = "SELECT * FROM leaky WHERE match_date <= ? ORDER BY match_id, team"
        before = con.execute(query, [cutoff]).df()
        con.execute(REWRITE_FUTURE, [cutoff])
        assert_frame_equal(before, con.execute(query, [cutoff]).df())


def test_no_market_or_result_columns_in_features(con):
    columns = set(con.sql("SELECT * FROM features").columns)
    outcome = set(con.sql("SELECT * FROM matches").columns) - {
        "match_id",
        "start_year",
        "match_date",
    }
    assert not columns & outcome
    assert not [
        c for c in columns if any(w in c for w in ("early", "close", "b365", "pin", "odds"))
    ]


@pytest.mark.skipif(not DB.exists(), reason="real data is not in the repository")
@pytest.mark.parametrize("cutoff", ["2004-12-26", "2016-01-02", "2020-06-20", "2025-05-18"])
def test_real_data_has_no_leak(cutoff):
    with build(db=":memory:") as con:
        assert_future_is_invisible(con, cutoff)


@pytest.mark.parametrize("cutoff", CUTOFFS[1:3])
def test_model_ratings_ignore_the_future(con, cutoff):
    """The Elo and goals models refit through time, so they get the same test as the SQL."""

    def ratings():
        matches = load_matches(con)
        table = feature_table(con, matches, premier_rows(matches, 2019, 2021), {}, SHOTS, ELO, 1)
        return table[table["match_date"] <= cutoff].drop(columns="result").reset_index(drop=True)

    before = ratings()
    assert (before["match_date"] == cutoff).any()
    con.execute(REWRITE_FUTURE, [cutoff])
    assert_frame_equal(before, ratings())


def test_second_stage_never_trains_on_its_own_season(con):
    matches = load_matches(con)
    table = feature_table(con, matches, premier_rows(matches, 2019, 2021), {}, SHOTS, ELO, 7)
    before = season_forward(table, FEATURES, logistic, [2020])
    table.loc[table["start_year"] >= 2020, "result"] = "D"
    assert np.array_equal(before, season_forward(table, FEATURES, logistic, [2020]), equal_nan=True)
