"""The live record: locked before kickoff, first forecast counts, late ones are void."""

import json
from datetime import UTC, datetime, timedelta

import pandas as pd
import pytest

from gap import LIVE_SEASON, live
from gap.build import build
from gap.signals import load_matches

NOW = datetime(2026, 12, 26, 9, 0, tzinfo=UTC)


@pytest.fixture
def matches(con):
    """Pretend the last made-up season is the live one, with results up to NOW."""
    table = load_matches(con)
    table.loc[table["start_year"] == 2021, "start_year"] = LIVE_SEASON
    table["match_date"] += pd.Timedelta(days=364 * 5)
    return table[table["match_date"] < "2026-12-26"].reset_index(drop=True)


@pytest.fixture
def fixtures(con):
    table = load_matches(con)
    table = table[(table["start_year"] == 2021) & (table["division"] == "E0")]
    kickoff = pd.to_datetime(table["match_date"]) + pd.Timedelta(days=364 * 5, hours=15)
    return pd.DataFrame({"home": table["home"], "away": table["away"],
                         "kickoff": kickoff.dt.tz_localize("UTC")})  # fmt: skip


def test_kickoff_times_handle_uk_summer_time():
    match = {"team1": "Arsenal FC", "team2": "Everton FC", "time": "15:00"}
    data = {"matches": [{**match, "date": "2027-01-09"}, {**match, "date": "2027-05-15"}]}
    assert [k.hour for k in live.parse_fixtures(data)["kickoff"]] == [15, 14]


def test_forecasts_are_only_for_unplayed_matches_inside_the_window(matches, fixtures):
    made = live.make_forecasts(matches, fixtures, NOW, {})
    assert made
    for f in made:
        assert NOW + live.MARGIN < datetime.fromisoformat(f["kickoff"]) <= NOW + live.HORIZON
        assert f["p_home"] + f["p_draw"] + f["p_away"] == pytest.approx(1)
        assert f["home"] in f["reason"]
    seen = {(f["home"], f["away"]): f for f in made}
    assert live.make_forecasts(matches, fixtures, NOW, seen) == []


def test_scoring_voids_late_forecasts_and_lists_missed_ones(matches, fixtures):
    played = matches[(matches["start_year"] == LIVE_SEASON) & (matches["division"] == "E0")]
    last = played[played["match_date"] == played["match_date"].max()]
    day = last["match_date"].iloc[0].date()
    start = datetime.combine(day, datetime.min.time(), UTC) - timedelta(days=10)
    probabilities = {"p_home": 0.5, "p_draw": 0.3, "p_away": 0.2}
    pairs = list(zip(last["home"], last["away"], strict=True))
    seen = {
        ("another", "match"): {"made_at": start.isoformat(), **probabilities},
        pairs[0]: {"made_at": (start + timedelta(days=9)).isoformat(), **probabilities},
        pairs[1]: {"made_at": (start + timedelta(days=11)).isoformat(), **probabilities},
    }
    out = live.score(matches, fixtures, seen, NOW)
    assert (out["scored"], len(out["void"]), len(out["missed"])) == (1, 1, 8)
    assert "market_log_loss" not in out  # too few matches to publish a market average


def test_first_saved_forecast_counts(tmp_path, monkeypatch):
    monkeypatch.setattr(live, "FORECASTS", tmp_path)
    for day, p in [("2027-01-01", 0.4), ("2027-01-03", 0.9)]:
        saved = {
            "made_at": day,
            "model": "m",
            "forecasts": [{"home": "A", "away": "B", "p_home": p}],
        }
        (tmp_path / f"{day}.json").write_text(json.dumps(saved))
    assert live.already_forecast()["A", "B"]["p_home"] == 0.4


def test_live_and_test_seasons_need_an_explicit_request(raw):
    (raw / "E0_2025.csv").write_bytes((raw / "E0_2021.csv").read_bytes())
    with build(raw, ":memory:", last=2025) as con:
        assert con.sql("SELECT max(start_year) FROM matches").fetchall() == [(2025,)]
