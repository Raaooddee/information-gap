"""Choose every setting on 2008/09 to 2018/19 and log every experiment, good or bad.

Usage: uv run python -m gap.tune   (about a minute, three small workers)
"""

import csv
import itertools
import json
from concurrent.futures import ProcessPoolExecutor
from functools import partial

import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier

from gap import ROOT, market, metrics
from gap.build import build
from gap.models import GoalsModel, elo_ratings, outcome_probabilities
from gap.signals import (
    GROUPS,
    blend,
    feature_table,
    load_matches,
    logistic,
    poisson_forecast,
    premier_rows,
    previous_seasons_rates,
    season_forward,
    weeks,
)

FIRST, LAST = 2008, 2018
WARM_UP = 2003  # earlier seasons only train the second-stage models
LOG = ROOT / "experiments.csv"


def goal_rates(matches, wanted, settings):
    return GoalsModel(**settings).walk_forward(matches, wanted, refit_days=7)


def main():
    con = build(db=":memory:")
    matches = load_matches(con)
    matches = matches[matches["start_year"] <= LAST].reset_index(drop=True)
    rows = premier_rows(matches, WARM_UP, LAST)
    tuned = matches["start_year"].to_numpy()[rows] >= FIRST
    y = metrics.outcome_index(matches["result"].iloc[rows][tuned])
    log = []

    def record(family, settings, p):
        p = p[tuned] if len(p) == len(rows) else p
        scores = [metrics.log_loss, metrics.brier, metrics.rps, metrics.accuracy]
        log.append([family, settings, len(y), *[round(float(s(p, y).mean()), 5) for s in scores]])
        return log[-1][3]

    record("baseline", "previous five seasons' rates", previous_seasons_rates(matches, rows))
    odds = matches.iloc[rows][["early_h", "early_d", "early_a"]].to_numpy()[tuned]
    for name, method in market.METHODS.items():
        record("market (early odds)", f"margin={name}", method(odds))

    table = matches.iloc[rows][["start_year", "result"]].reset_index(drop=True)
    seasons = range(FIRST, LAST + 1)
    best = {}
    for k, edge, new in itertools.product([10, 15, 20, 30], [50, 80], [1300, 1400]):
        table["elo_gap"] = elo_ratings(matches, k, edge, new)[rows]
        loss = record("elo", f"k={k} home_edge={edge} newcomer={new}",
                      season_forward(table, ["elo_gap"], logistic, seasons))  # fmt: skip
        best["elo"] = min(best.get("elo", (9,)), (loss, {"k": k, "home_edge": edge, "newcomer": new}),
                          key=lambda r: r[0])  # fmt: skip

    wanted = rows[tuned]
    with ProcessPoolExecutor(max_workers=3) as pool:

        def try_all(options):
            rates = pool.map(partial(goal_rates, matches, wanted), options)
            for settings, rate in zip(options, rates, strict=True):
                loss = record("poisson", settings, outcome_probabilities(*rate))
                name = "shots" if settings["shots_weight"] else "goals"
                best[name] = min(best.get(name, (9,)), (loss, settings, rate), key=lambda r: r[0])

        grid = itertools.product([180, 365, 540, 730], [0.0, 0.3, 0.6, 0.9])
        try_all([{"half_life": h, "shots_weight": s, "ridge": 3} for h, s in grid])
        try_all([{**best[n][1], "ridge": r}
                 for n in ["goals", "shots"] for r in [0.3, 0.6, 1, 8, 16]])  # fmt: skip
    for name in ["goals", "shots"]:
        for rho in [-0.10, -0.05, 0.05]:
            record("dixon-coles", {**best[name][1], "rho": rho},
                   outcome_probabilities(*best[name][2], rho))  # fmt: skip

    full = feature_table(con, matches, rows, best["goals"][1], best["shots"][1], best["elo"][1], 7)
    everything = [c for g in GROUPS.values() for c in g]
    forecasts = {}
    for alpha in [1000, 100, 10, 1]:
        forecasts[alpha] = season_forward(full, everything, lambda a=alpha: logistic(a), seasons)
        record("logistic, all features", f"alpha={alpha}", forecasts[alpha])
    for depth, leaf in [(2, 100), (3, 200)]:

        def boosted(depth=depth, leaf=leaf):
            return HistGradientBoostingClassifier(learning_rate=0.03, max_iter=120, max_depth=depth,
                                                  min_samples_leaf=leaf, random_state=0)  # fmt: skip

        record("gradient boosting, all features", f"depth={depth} leaf={leaf}",
               season_forward(full, everything, boosted, seasons))  # fmt: skip
    for group, columns in GROUPS.items():
        keep = [c for c in everything if c not in columns]
        record("logistic, one group removed", f"without {group}",
               season_forward(full, keep, logistic, seasons))  # fmt: skip
    ratings = GROUPS["results"] + GROUPS["goals"] + GROUPS["shots"]
    record("logistic, ratings only", "alpha=100",
           season_forward(full, ratings, logistic, seasons))  # fmt: skip
    goals = poisson_forecast(full, "goals", rho=-0.05)
    record("goals model used in blends", "rho=-0.05", goals)
    for w in [0.25, 0.5, 0.75]:
        record("blend: goals model + logistic", f"logistic weight={w}",
               blend(goals, forecasts[100], w))  # fmt: skip

    # Does anything beat the plain goals model by more than luck?
    week = weeks(full)[tuned]
    base = metrics.log_loss(goals[tuned], y)
    candidates = {
        "logistic": forecasts[100],
        "logistic, ratings only": season_forward(full, ratings, logistic, seasons),
        "blend": blend(goals, forecasts[100]),
    }
    selection = {
        name: metrics.mean_ci(week, metrics.log_loss(p[tuned], y) - base)
        for name, p in candidates.items()
    }
    (ROOT / "results").mkdir(exist_ok=True)
    (ROOT / "results" / "selection.json").write_text(json.dumps(selection, indent=1) + "\n")
    print("log loss minus the goals model (negative is better), 95% interval")
    for name, ci in selection.items():
        print(f"  {name}: {ci[0]:+.4f} [{ci[1]:+.4f}, {ci[2]:+.4f}]")

    with LOG.open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow("family settings matches log_loss brier rps accuracy".split())
        writer.writerows(log)
    for name in ["elo", "goals", "shots"]:
        print("best", name, best[name][:2])
    print(f"{len(log)} experiments saved to {LOG.name}")


if __name__ == "__main__":
    np.seterr(all="raise", under="ignore")
    main()
