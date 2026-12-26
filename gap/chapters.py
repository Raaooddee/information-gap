"""Side studies: a leak probe, promoted clubs, and home advantage.

Usage: uv run python -m gap.chapters   (about a minute; writes results/chapters.json)
"""

import json

import numpy as np

from gap import ROOT, metrics
from gap.build import build
from gap.evaluate import ci
from gap.final import GOALS, RHO
from gap.market import power
from gap.models import GoalsModel, outcome_probabilities
from gap.signals import load_matches, premier_rows, weeks

STAGES = [("Matches 1 to 5", 0, 5), ("Matches 6 to 12", 5, 12),
          ("Matches 13 to 19", 12, 19), ("Matches 20 to 38", 19, 38)]  # fmt: skip


def delay_test(matches, first=2019, last=2019):
    """Hide the most recent results from the model for longer and longer.

    A leak through recent matches would show up as a sudden, large loss of skill with a short delay.
    """
    rows = premier_rows(matches, first, last)
    y = metrics.outcome_index(matches["result"].iloc[rows])
    model = GoalsModel(**GOALS).prepare(matches)
    out = {}
    for delay in [0, 1, 3, 7, 28]:
        p = np.zeros((len(rows), 3))
        for day in np.unique(model.day[rows]):
            here = model.day[rows] == day
            p[here] = outcome_probabilities(*model.fit(day - delay).rates(rows[here]), RHO)
        out[delay] = round(float(metrics.log_loss(p, y).mean()), 5)
    return out


def promoted_clubs(con, matches, first=2008, last=2024):
    """Expected against actual points for promoted clubs, by how far into the season it is."""
    rows = premier_rows(matches, first, last)
    p = outcome_probabilities(*GoalsModel(**GOALS).walk_forward(matches, rows), RHO)
    info = matches.iloc[rows].reset_index(drop=True)
    market = power(info[["early_h", "early_d", "early_a"]].to_numpy())
    y, week = metrics.outcome_index(info["result"]), weeks(info)
    flags = con.sql("""SELECT match_id, home_promoted, away_promoted, home_played, away_played
                       FROM features""").df().set_index("match_id").loc[info["match_id"]]  # fmt: skip
    home_new = flags["home_promoted"].to_numpy(dtype=bool)
    away_new = flags["away_promoted"].to_numpy(dtype=bool)
    one = home_new ^ away_new  # exactly one promoted club, so there is one side to follow
    points_home, points_away = np.array([3, 1, 0]), np.array([0, 1, 3])
    actual = np.where(home_new, points_home[y], points_away[y])
    played = np.where(home_new, flags["home_played"], flags["away_played"])

    def expected(q):
        return np.where(home_new, q @ points_home, q @ points_away)

    gap = metrics.log_loss(p, y) - metrics.log_loss(market, y)
    out = {"seasons": [first, last], "clubs": 3 * (last - first + 1), "stages": []}
    for name, low, high in STAGES:
        m = one & (played >= low) & (played < high)
        same_stage = ~home_new & ~away_new & (played >= low) & (played < high)
        out["stages"].append({
            "stage": name, "n": int(m.sum()), "actual_points": round(float(actual[m].mean()), 3),
            "model_minus_actual": ci(metrics.mean_ci(week[m], (expected(p) - actual)[m])),
            "market_minus_actual": ci(metrics.mean_ci(week[m], (expected(market) - actual)[m])),
            "gap_to_early_odds": ci(metrics.mean_ci(week[m], gap[m])),
            "gap_other_matches": ci(metrics.mean_ci(week[same_stage], gap[same_stage])),
        })  # fmt: skip
    return out


def home_advantage(matches):
    """Home minus away points per match, by season, and the change between two long periods."""
    premier = matches[matches["division"] == "E0"]
    edge = premier["result"].map({"H": 3, "D": 0, "A": -3}).to_numpy(dtype=float)
    year, week = premier["start_year"].to_numpy(), weeks(premier)
    closed = premier["match_date"].between("2020-06-17", "2021-05-23").to_numpy()
    periods = {
        "2000/01 to 2009/10": year <= 2009, "2010/11 to 2019/20, before closed doors":
        (year >= 2010) & (year <= 2019) & ~closed, "Closed or limited crowds": closed,
        "2021/22 to 2024/25": year >= 2021,
    }  # fmt: skip
    early, late = periods["2000/01 to 2009/10"], periods["2021/22 to 2024/25"]
    change = (metrics.week_draws(week[late], [edge[late]], seed=1)
              - metrics.week_draws(week[early], [edge[early]], seed=2))[:, 0]  # fmt: skip
    return {
        "periods": {k: {"n": int(m.sum()), "edge": ci(metrics.mean_ci(week[m], edge[m])),
                        "home_win": round(float((edge[m] == 3).mean()), 4)}
                    for k, m in periods.items()},
        "by_season": {int(s): round(float(edge[year == s].mean()), 4) for s in np.unique(year)},
        "change_first_to_last_period": ci(
            (edge[late].mean() - edge[early].mean(), *metrics.interval(change))),
    }  # fmt: skip


def main():
    con = build(db=":memory:")
    matches = load_matches(con)
    out = {
        "delay_test_2019": delay_test(matches),
        "delay_test_all": delay_test(matches, 2019, 2024),
        "promoted": promoted_clubs(con, matches),
        "home_advantage": home_advantage(matches),
    }
    (ROOT / "results" / "chapters.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=None))


if __name__ == "__main__":
    main()
