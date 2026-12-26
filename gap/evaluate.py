"""Score the frozen model against the market and explain the gap.

Usage: uv run python -m gap.evaluate   (about a minute; writes results/development.json)
"""

import itertools
import json

import numpy as np
import pandas as pd

from gap import ROOT, metrics
from gap.build import build
from gap.final import TRAIN_FROM, VERSION, everything, ladder, signals
from gap.signals import GROUPS, blend, load_matches, weeks

FIRST, LAST = 2019, 2024
RESULTS = ROOT / "results"


def ci(values):
    return [round(float(v), 5) for v in values]


def score_table(forecasts, y, week):
    scores = {"log_loss": metrics.log_loss, "brier": metrics.brier, "rps": metrics.rps,
              "accuracy": metrics.accuracy}  # fmt: skip
    return {
        name: {s: ci(metrics.mean_ci(week, f(p, y))) for s, f in scores.items()}
        for name, p in forecasts.items()
    }


def calibration(p, y, week, edges=(0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 1.0)):
    """Pool all home, draw and away probabilities: when we say 60%, how often does it happen?"""
    said, happened, block = p.ravel(), np.eye(3)[y].ravel(), np.repeat(week, 3)
    rows = []
    for low, high in itertools.pairwise(edges):
        inside = (said >= low) & (said < high)
        if inside.sum() >= 20:
            rows.append({"n": int(inside.sum()), "said": round(float(said[inside].mean()), 4),
                         "happened": ci(metrics.mean_ci(block[inside], happened[inside]))})  # fmt: skip
    return rows


def top_six_last_season(matches):
    """(season, club) pairs that finished in the top six the season before."""
    premier = matches[matches["division"] == "E0"]
    home = premier.assign(team=premier["home"], gd=premier["home_goals"] - premier["away_goals"],
                          pts=premier["result"].map({"H": 3, "D": 1, "A": 0}))  # fmt: skip
    away = premier.assign(team=premier["away"], gd=premier["away_goals"] - premier["home_goals"],
                          pts=premier["result"].map({"A": 3, "D": 1, "H": 0}))  # fmt: skip
    table = pd.concat([home, away]).groupby(["start_year", "team"])[["pts", "gd"]].sum()
    table = table.sort_values(["pts", "gd"], ascending=False).groupby("start_year").head(6)
    return {(year + 1, team) for year, team in table.index}


def breakdown_groups(info, market):
    top = market.max(axis=1)
    played = info["played"].to_numpy()
    promoted = (info["home_promoted"] + info["away_promoted"]).to_numpy() > 0
    closed = info["match_date"].between("2020-06-17", "2021-05-23").to_numpy()
    big = info["big"].to_numpy()
    return {
        "Favorite strength": {
            "No clear favorite (top chance under 45%)": top < 0.45,
            "Mild favorite (45 to 60%)": (top >= 0.45) & (top < 0.60),
            "Strong favorite (60 to 75%)": (top >= 0.60) & (top < 0.75),
            "Huge favorite (75% or more)": top >= 0.75,
        },
        "Season stage": {
            "First 5 matches": played < 5,
            "Matches 6 to 19": (played >= 5) & (played < 19),
            "Second half": played >= 19,
        },
        "Promoted clubs": {"Promoted club involved": promoted, "No promoted club": ~promoted},
        "Big matches": {"Both in last season's top six": big, "All other matches": ~big},
        "Crowds": {"Closed or limited crowds, 2020 to 2021": closed, "Normal crowds": ~closed},
    }


def explain(matches, table, forecasts, y, week, keep, seasons):
    """Where the model loses to the closing odds, and which information it relies on."""
    loss = {name: metrics.log_loss(p, y) for name, p in forecasts.items()}
    gap = loss["model"] - loss["closing odds"]
    top_six = top_six_last_season(matches)
    info = table[keep].copy()
    sides = matches.set_index("match_id").loc[info["match_id"], ["home", "away"]].to_numpy()
    info["big"] = [
        (s, h) in top_six and (s, a) in top_six
        for s, (h, a) in zip(info["start_year"], sides, strict=True)
    ]
    groups = {
        title: {
            name: {"n": int(m.sum()), "gap": ci(metrics.mean_ci(week[m], gap[m]))}
            for name, m in options.items() if m.sum() >= 20
        }
        for title, options in breakdown_groups(info, forecasts["closing odds"]).items()
    }  # fmt: skip
    removed = {}
    for group in GROUPS:
        p = everything(table, seasons, leave_out=group)[keep]
        removed[group] = ci(metrics.mean_ci(week, metrics.log_loss(p, y) - loss["everything"]))
    draws = {
        name: {"predicted": round(float(forecasts[name][:, 1].mean()), 4)}
        for name in ["average rates", "model", "closing odds"]
    }
    draws["actual"] = ci(metrics.mean_ci(week, (y == 1).astype(float)))
    return {"groups": groups, "cost_of_removing": removed, "draws": draws}


def evaluate(con, first, last, name):
    matches = load_matches(con)
    matches = matches[matches["start_year"] <= last].reset_index(drop=True)
    seasons = range(first, last + 1)
    table = signals(con, matches, last)
    keep = table["start_year"].ge(first).to_numpy()
    forecasts = {k: p[keep] for k, p in ladder(matches, table, seasons).items()}
    if not all(np.isfinite(p).all() for p in forecasts.values()):
        raise ValueError("A forecast is missing for at least one match")
    y, week = metrics.outcome_index(table["result"][keep]), weeks(table)[keep]
    loss = {k: metrics.log_loss(p, y) for k, p in forecasts.items()}
    base, market = loss["average rates"], loss["closing odds"]
    year = table["start_year"][keep].to_numpy()

    def share(k, m=slice(None)):
        return ci(metrics.share_recovered(week[m], base[m], loss[k][m], market[m]))

    normal = ~table["match_date"][keep].between("2020-06-17", "2021-05-23").to_numpy()
    out = {
        "model_version": VERSION, "seasons": [first, last], "matches": len(y),
        "weeks": len(np.unique(week)),
        "scores": score_table(forecasts, y, week),
        "share_recovered": {k: share(k) for k in ["results only", "model", "everything", "early odds"]},
        "share_recovered_normal_crowds": share("model", normal),
        "share_by_season": {int(s): share("model", year == s) for s in seasons},
        "gap_to_closing": ci(metrics.mean_ci(week, loss["model"] - market)),
        "gap_to_early": ci(metrics.mean_ci(week, loss["model"] - loss["early odds"])),
        "early_to_closing": ci(metrics.mean_ci(week, loss["early odds"] - market)),
        "everything_vs_model": ci(metrics.mean_ci(week, loss["everything"] - loss["model"])),
        "gap_already_there_early": ci(metrics.share_recovered(
            week, loss["model"], loss["early odds"], market)),
        "model_vs_average": ci(metrics.mean_ci(week, loss["model"] - base)),
        "market_plus_20pct_model": ci(metrics.mean_ci(week, metrics.log_loss(
            blend(forecasts["closing odds"], forecasts["model"], 0.2), y) - market)),
        "calibration": {k: calibration(forecasts[k], y, week) for k in ["model", "closing odds"]},
        **explain(matches, table, forecasts, y, week, keep, seasons),
    }  # fmt: skip
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / f"{name}.json").write_text(json.dumps(out, indent=1) + "\n")
    return out


def summary(out):
    first, last = out["seasons"]
    print(f"{first}/{first % 100 + 1:02d} to {last}/{last % 100 + 1:02d}, {out['matches']} matches")
    for name, s in out["scores"].items():
        print(f"  {name:14s}" + "  ".join(f"{k} {v[0]:.4f}" for k, v in s.items()))
    keys = ["share_recovered", "share_recovered_normal_crowds", "share_by_season",
            "gap_to_closing", "gap_to_early", "gap_already_there_early", "early_to_closing", "everything_vs_model",
            "model_vs_average", "market_plus_20pct_model", "groups", "cost_of_removing",
            "draws"]  # fmt: skip
    for key in keys:
        print(key, json.dumps(out[key], indent=1) if key == "groups" else out[key])


if __name__ == "__main__":
    assert TRAIN_FROM < FIRST
    summary(evaluate(build(db=":memory:"), FIRST, LAST, "development"))
