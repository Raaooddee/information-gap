"""Publish forecasts before kickoff, then score them. Saved forecasts are never edited.

Usage: uv run python -m gap.live            matches in the next five days
       uv run python -m gap.live --days 10  look further ahead, for example before a long pause
"""

import json
import sys
import urllib.request
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from gap import LIVE_SEASON, ROOT, metrics
from gap.build import build
from gap.evaluate import RESULTS, ci
from gap.final import GOALS, RHO, VERSION
from gap.market import power
from gap.models import GoalsModel, outcome_probabilities
from gap.signals import load_matches, previous_seasons_rates, weeks

FIXTURES = ("https://raw.githubusercontent.com/openfootball/football.json/master/"
            f"{LIVE_SEASON}-{(LIVE_SEASON + 1) % 100:02d}/en.1.json")  # fmt: skip
FORECASTS = ROOT / "forecasts"
UK = ZoneInfo("Europe/London")
HORIZON = timedelta(days=5)  # runs are three or four days apart, so this leaves a day to spare
MARGIN = timedelta(minutes=30)  # nothing this close to kickoff, so the commit lands in time
LATE_AFTER = timedelta(days=5)  # results normally arrive within a few days
MARKET_MINIMUM = 20  # publish market scores only as an average over at least this many matches

# openfootball name -> football-data.co.uk name
CLUBS = {
    "AFC Bournemouth": "Bournemouth", "Arsenal FC": "Arsenal", "Aston Villa FC": "Aston Villa",
    "Brentford FC": "Brentford", "Brighton & Hove Albion FC": "Brighton", "Burnley FC": "Burnley",
    "Chelsea FC": "Chelsea", "Coventry City FC": "Coventry", "Crystal Palace FC": "Crystal Palace",
    "Everton FC": "Everton", "Fulham FC": "Fulham", "Hull City AFC": "Hull",
    "Ipswich Town FC": "Ipswich", "Leeds United FC": "Leeds", "Leicester City FC": "Leicester",
    "Liverpool FC": "Liverpool", "Luton Town FC": "Luton", "Manchester City FC": "Man City",
    "Manchester United FC": "Man United", "Middlesbrough FC": "Middlesbrough",
    "Millwall FC": "Millwall", "Newcastle United FC": "Newcastle",
    "Nottingham Forest FC": "Nott'm Forest", "Southampton FC": "Southampton",
    "Sunderland AFC": "Sunderland", "Tottenham Hotspur FC": "Tottenham",
    "West Ham United FC": "West Ham", "Wolverhampton Wanderers FC": "Wolves",
}  # fmt: skip


def parse_fixtures(data):
    rows = []
    for match in data["matches"]:
        unknown = {match["team1"], match["team2"]} - CLUBS.keys()
        if unknown:
            sys.exit(f"Unknown club in the fixture list: {unknown}. Add it to CLUBS.")
        local = datetime.fromisoformat(f"{match['date']}T{match['time']}").replace(tzinfo=UK)
        rows.append({"home": CLUBS[match["team1"]], "away": CLUBS[match["team2"]],
                     "kickoff": local.astimezone(UTC)})  # fmt: skip
    return pd.DataFrame(rows).sort_values(["kickoff", "home"], ignore_index=True)


def reason(home, away, home_goals, away_goals, model, clubs):
    """One plain sentence, built only from numbers the model actually used."""
    n = model.n_teams
    current = np.array([model.index[c] for c in clubs])
    attack, defence = model.beta[current], model.beta[n + current]
    rank = {c: (1 + int((attack > attack[i]).sum()), 1 + int((defence > defence[i]).sum()))
            for i, c in enumerate(clubs)}  # fmt: skip
    difference = home_goals - away_goals
    ahead = home if difference > 0 else away
    return (f"{home}'s attack ranks {rank[home][0]} of {len(clubs)} and defense {rank[home][1]}. "
            f"{away}'s attack ranks {rank[away][0]} and defense {rank[away][1]}. "
            + ("With home advantage, that points to a close match."
               if abs(difference) < 0.25 else
               f"With home advantage, that favors {ahead} by {abs(difference):.1f} goals on average."))  # fmt: skip


def already_forecast():
    """The first forecast for a match is the one that counts."""
    seen = {}
    for path in sorted(FORECASTS.glob("*.json")):
        saved = json.loads(path.read_text())
        for f in saved["forecasts"]:
            seen.setdefault((f["home"], f["away"]),
                            {**f, "made_at": saved["made_at"], "model": saved["model"]})  # fmt: skip
    return seen


def make_forecasts(matches, fixtures, now, seen, horizon=HORIZON):
    """Forecast matches kicking off soon that do not have a forecast yet."""
    soon = fixtures[(fixtures["kickoff"] > now + MARGIN) & (fixtures["kickoff"] <= now + horizon)]
    soon = soon[[(h, a) not in seen for h, a in zip(soon["home"], soon["away"], strict=True)]]
    played = matches[["home", "away", "start_year", "division"]]
    done = played[(played["start_year"] == LIVE_SEASON) & (played["division"] == "E0")]
    done = set(zip(done["home"], done["away"], strict=True))
    soon = soon[[(h, a) not in done for h, a in zip(soon["home"], soon["away"], strict=True)]]
    if soon.empty:
        return []
    clubs = sorted(set(fixtures["home"]))
    model = GoalsModel(**GOALS).prepare(matches)
    model.fit((now.date() - date(1970, 1, 1)).days + 1)  # +1 so that every loaded result counts
    home_goals, away_goals = model.rates_for(soon["home"], soon["away"])
    p = outcome_probabilities(home_goals, away_goals, RHO)
    return [
        {"home": f.home, "away": f.away, "kickoff": f.kickoff.isoformat(),
         "p_home": round(float(q[0]), 4), "p_draw": round(float(q[1]), 4),
         "p_away": round(1 - round(float(q[0]), 4) - round(float(q[1]), 4), 4),
         "reason": reason(f.home, f.away, hg, ag, model, clubs)}
        for f, q, hg, ag in zip(soon.itertuples(), p, home_goals, away_goals, strict=True)
    ]  # fmt: skip


def score(matches, fixtures, seen, now):
    """Compare saved forecasts with results. Late forecasts are void, missing ones are listed."""
    live = matches[(matches["start_year"] == LIVE_SEASON) & (matches["division"] == "E0")]
    live = live.reset_index(drop=True)
    first_run = min((f["made_at"] for f in seen.values()), default=None)
    kept, record, void, missed = [], [], [], []
    for i, m in live.iterrows():
        clock = m["kickoff_uk"]
        clock = datetime.min.time() if pd.isna(clock) else clock
        kickoff = datetime.combine(m["match_date"].date(), clock, UK).astimezone(UTC)
        forecast = seen.get((m["home"], m["away"]))
        label = {"home": m["home"], "away": m["away"], "date": str(m["match_date"].date())}
        if forecast is None:
            if first_run and kickoff > datetime.fromisoformat(first_run) + HORIZON:
                missed.append(label)
        elif datetime.fromisoformat(forecast["made_at"]) >= kickoff:
            void.append(label)
        else:
            kept.append(i)
            record.append({**label, "p": [forecast[k] for k in ("p_home", "p_draw", "p_away")],
                           "result": m["result"], "made_at": forecast["made_at"],
                           "score": f"{int(m['home_goals'])}-{int(m['away_goals'])}"})  # fmt: skip
    newest = live["match_date"].max()
    due = fixtures[fixtures["kickoff"] < now - LATE_AFTER]
    played = set(zip(live["home"], live["away"], strict=True))
    unreported = sum((h, a) not in played
                     for h, a in zip(due["home"], due["away"], strict=True)
                     )  # fmt: skip
    out = {
        "updated": now.isoformat(timespec="seconds"), "model_version": VERSION,
        "results_through": None if pd.isna(newest) else str(newest.date()),
        "matches_awaiting_results": int(unreported),
        "scored": len(record), "record": record, "void": void, "missed": missed,
    }  # fmt: skip
    if record:
        p, y = (
            np.array([r["p"] for r in record]),
            metrics.outcome_index(r["result"] for r in record),
        )
        week = weeks(live.loc[kept])
        base = previous_seasons_rates(matches, matches.index[matches["match_id"].isin(
            live.loc[kept, "match_id"])].to_numpy())  # fmt: skip
        loss = metrics.log_loss(p, y)
        out["model_log_loss"] = ci(metrics.mean_ci(week, loss))
        out["average_rates_log_loss"] = ci(metrics.mean_ci(week, metrics.log_loss(base, y)))
        out["model_accuracy"] = ci(metrics.mean_ci(week, metrics.accuracy(p, y)))
        odds = live.loc[kept, ["close_h", "close_d", "close_a"]].to_numpy(dtype=float)
        priced = ~np.isnan(odds).any(axis=1)
        if priced.sum() >= MARKET_MINIMUM:
            market = metrics.log_loss(power(odds[priced]), y[priced])
            out["market_matches"] = int(priced.sum())
            out["market_log_loss"] = ci(metrics.mean_ci(week[priced], market))
            out["gap_to_closing"] = ci(metrics.mean_ci(week[priced], loss[priced] - market))
    return out


def main(horizon=HORIZON):
    if not (RESULTS / "final_test.json").exists():
        sys.exit("The final test has not been run, so the live season stays sealed.")
    now = datetime.now(UTC)
    with urllib.request.urlopen(FIXTURES, timeout=30) as response:
        fixtures = parse_fixtures(json.load(response))
    matches = load_matches(build(db=":memory:", last=LIVE_SEASON))
    status = score(matches, fixtures, already_forecast(), now)
    new = make_forecasts(matches, fixtures, now, already_forecast(), horizon)
    if new:
        FORECASTS.mkdir(exist_ok=True)
        path = FORECASTS / f"{now:%Y-%m-%dT%H%MZ}.json"
        saved = {"made_at": now.isoformat(timespec="seconds"), "model": VERSION,
                 "results_through": status["results_through"], "forecasts": new}  # fmt: skip
        with path.open("x") as f:  # "x" refuses to overwrite an existing file
            f.write(json.dumps(saved, indent=1, ensure_ascii=False) + "\n")
    (RESULTS / "live.json").write_text(json.dumps(status, indent=1, ensure_ascii=False) + "\n")
    print(f"{len(new)} new forecasts, {status['scored']} scored, "
          f"results through {status['results_through']}")  # fmt: skip


if __name__ == "__main__":
    main(timedelta(days=int(sys.argv[2])) if "--days" in sys.argv else HORIZON)
