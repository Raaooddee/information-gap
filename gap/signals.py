"""Everything the final forecast is built from, computed walk-forward."""

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from gap import metrics
from gap.models import GoalsModel, elo_ratings, outcome_probabilities

# Feature groups for the machine learning models. Removing one at a time shows what matters.
GROUPS = {
    "results": ["elo_gap"],
    "goals": ["goals_home", "goals_away"],
    "shots": ["shots_home", "shots_away"],
    "form": ["points10_gap", "goals10_gap", "sot10_gap"],
    "rest": ["rest_gap"],
    "season stage": ["played", "home_promoted", "away_promoted"],
}


def load_matches(con):
    return con.sql("SELECT * FROM matches ORDER BY match_date, match_id").df()


def premier_rows(matches, first, last):
    keep = (matches["division"] == "E0") & matches["start_year"].between(first, last)
    return np.flatnonzero(keep)


def previous_seasons_rates(matches, rows, seasons=5):
    """Baseline: home/draw/away shares over the previous five Premier League seasons."""
    premier = matches[matches["division"] == "E0"]
    p = np.zeros((len(rows), 3))
    years = matches["start_year"].to_numpy()[rows]
    for year in np.unique(years):
        past = premier.loc[premier["start_year"].between(year - seasons, year - 1), "result"]
        p[years == year] = [(past == o).mean() for o in metrics.OUTCOMES]
    return p


def feature_table(con, matches, rows, goals_model, shots_model, elo, refit_days=1):
    """One row per wanted match: ratings from the models plus the SQL features."""
    out = matches.iloc[rows][["match_id", "start_year", "match_date", "result"]].copy()
    out["elo_gap"] = elo_ratings(matches, **elo)[rows]
    for name, settings in [("goals", goals_model), ("shots", shots_model)]:
        home, away = GoalsModel(**settings).walk_forward(matches, rows, refit_days)
        out[f"{name}_home"], out[f"{name}_away"] = np.log(home), np.log(away)
    out = out.merge(con.sql("SELECT * EXCLUDE (start_year, match_date) FROM features").df(),
                    on="match_id", how="left", validate="one_to_one")  # fmt: skip
    out["points10_gap"] = out["home_points10"] - out["away_points10"]
    out["goals10_gap"] = (out["home_goals_for10"] - out["home_goals_against10"]
                          - out["away_goals_for10"] + out["away_goals_against10"])  # fmt: skip
    out["sot10_gap"] = (out["home_sot_for10"] - out["home_sot_against10"]
                        - out["away_sot_for10"] + out["away_sot_against10"])  # fmt: skip
    # Beyond two weeks, extra rest stops meaning anything.
    out["rest_gap"] = out["home_rest_days"].clip(upper=14) - out["away_rest_days"].clip(upper=14)
    out["played"] = out[["home_played", "away_played"]].min(axis=1)
    for column in ["home_promoted", "away_promoted"]:
        out[column] = out[column].astype("float")
    used = [c for group in GROUPS.values() for c in group]
    out[used] = out[used].astype(float)
    filler = {c: 0.0 for c in used if c.endswith(("_gap", "promoted"))}
    return out.fillna(filler)


def logistic(alpha=100):
    """Higher alpha pulls the weights harder toward zero."""
    return make_pipeline(StandardScaler(), LogisticRegression(alpha=alpha, max_iter=2000))


def season_forward(table, columns, make_model, seasons):
    """Train on every earlier season, forecast the next one. Never trains on its own season."""
    p = np.full((len(table), 3), np.nan)
    order = [["A", "D", "H"].index(o) for o in metrics.OUTCOMES]  # sklearn sorts class names
    for year in seasons:
        past, now = table["start_year"] < year, table["start_year"] == year
        model = make_model().fit(table.loc[past, columns], table.loc[past, "result"])
        p[now] = model.predict_proba(table.loc[now, columns])[:, order]
    return p


def poisson_forecast(table, name, rho=0.0):
    home, away = np.exp(table[f"{name}_home"]), np.exp(table[f"{name}_away"])
    return outcome_probabilities(home.to_numpy(), away.to_numpy(), rho)


def blend(p, q, weight=0.5):
    """Weighted geometric average of two forecasts."""
    mixed = p ** (1 - weight) * q**weight
    return mixed / mixed.sum(axis=1, keepdims=True)


def weeks(table):
    """Calendar week number, starting on Mondays, used as the resampling block."""
    return (
        (pd.to_datetime(table["match_date"]) - pd.Timestamp("2000-01-03")).dt.days // 7
    ).to_numpy()
