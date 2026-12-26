"""The frozen model: GOALS and RHO. The rest are comparisons.

Every setting was chosen on seasons through 2018/19 by gap/tune.py.
"""

from gap.market import power
from gap.signals import (
    GROUPS,
    blend,
    feature_table,
    logistic,
    poisson_forecast,
    premier_rows,
    previous_seasons_rates,
    season_forward,
)

VERSION = "goals-1"  # the goals model with the Dixon-Coles adjustment
ELO = {"k": 15, "home_edge": 80, "newcomer": 1400}
GOALS = {"half_life": 365, "shots_weight": 0.0, "ridge": 0.3}
SHOTS = {"half_life": 365, "shots_weight": 0.3, "ridge": 0.3}
GOALS_YEARS = 5  # how much history the goals model reads
RHO = -0.05
TRAIN_FROM = 2003
FEATURES = [c for group in GROUPS.values() for c in group]


def signals(con, matches, last, refit_days=1):
    """Features for every Premier League match from 2003/04, each built only from earlier days."""
    return feature_table(con, matches, premier_rows(matches, TRAIN_FROM, last),
                         GOALS, SHOTS, ELO, refit_days)  # fmt: skip


def everything(table, seasons, leave_out=None):
    """The goals model blended with a logistic regression on every feature group.

    It won on the tuning seasons but not on later ones, so it is reported, not shipped.
    """
    kept = [c for c in FEATURES if c not in GROUPS.get(leave_out, [])]
    return blend(poisson_forecast(table, "goals", RHO),
                 season_forward(table, kept, logistic, seasons))  # fmt: skip


def ladder(matches, table, seasons):
    """Forecasts in order of how much they know, from nothing to the market at kickoff."""
    rows = premier_rows(matches, TRAIN_FROM, int(table["start_year"].max()))
    odds = matches.iloc[rows]
    return {
        "average rates": previous_seasons_rates(matches, rows),
        "results only": season_forward(table, ["elo_gap"], logistic, seasons),
        "model": poisson_forecast(table, "goals", RHO),
        "everything": everything(table, seasons),
        "early odds": power(odds[["early_h", "early_d", "early_a"]].to_numpy()),
        "closing odds": power(odds[["close_h", "close_d", "close_a"]].to_numpy()),
    }
