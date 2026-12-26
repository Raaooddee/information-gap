"""The site builds in every state, and saved forecasts have never been touched."""

import json
import subprocess

import pytest

from gap import ROOT, live, site


def test_saved_forecasts_were_never_edited_or_deleted():
    log = subprocess.run(
        ["git", "log", "--diff-filter=MDRT", "--name-status", "--format=", "--", "forecasts/*.json",
         "PREREGISTRATION.md"], cwd=ROOT, capture_output=True, text=True, check=True)  # fmt: skip
    assert log.stdout.strip() == ""


@pytest.mark.parametrize("state", ["before launch", "live"])
def test_pages_build(tmp_path, monkeypatch, state):
    results, forecasts = tmp_path / "results", tmp_path / "forecasts"
    forecasts.mkdir()
    results.mkdir()
    for name in ["development", "chapters"]:
        (results / f"{name}.json").write_text((ROOT / "results" / f"{name}.json").read_text())
    if state == "live":
        ahead = {"home": "Nott'm Forest", "away": "Arsenal", "kickoff": "2027-01-02T15:00:00+00:00",
                 "p_home": 0.2, "p_draw": 0.25, "p_away": 0.55, "reason": "Made-up reason."}  # fmt: skip
        done = {"home": "Everton", "away": "Leeds", "date": "2026-12-28", "p": [0.4, 0.3, 0.3],
                "result": "H", "score": "2-1", "made_at": "2026-12-26T08:00:00+00:00"}  # fmt: skip
        (forecasts / "a.json").write_text(json.dumps({"forecasts": [ahead]}))
        (results / "live.json").write_text(json.dumps({
            "updated": "2026-12-29T08:00:00+00:00", "matches_awaiting_results": 3, "scored": 1,
            "record": [done], "void": [], "missed": [], "model_log_loss": [0.9, 0.8, 1.0],
            "average_rates_log_loss": [1.0, 0.9, 1.1]}))  # fmt: skip
        dev = json.loads((results / "development.json").read_text())
        (results / "final_test.json").write_text(json.dumps(dev))
    monkeypatch.setattr(site, "RESULTS", results)
    monkeypatch.setattr(site, "FORECASTS", forecasts)
    monkeypatch.setattr(site, "OUT", tmp_path / "site")
    assert live.FORECASTS == ROOT / "forecasts"
    site.main()
    home = (tmp_path / "site" / "index.html").read_text()
    assert ("Nott&#x27;m Forest v Arsenal" in home) == (state == "live")
    assert ("running late" in home) == (state == "live")
    assert ("have not started yet" in home) == (state != "live")


def test_readme_numbers_match_the_saved_results():
    readme = (ROOT / "README.md").read_text()
    dev = json.loads((ROOT / "results" / "development.json").read_text())
    for name in ["results only", "model", "everything", "early odds"]:
        ci = dev["share_recovered"][name]
        assert f"{site.pct(ci[0])} ({site.between(ci)})" in readme, name
    for scores in dev["scores"].values():
        for metric in ["log_loss", "brier", "rps"]:
            assert f"{scores[metric][0]:.4f}" in readme
    experiments = len((ROOT / "experiments.csv").read_text().splitlines()) - 1
    assert f"all {experiments} tuning experiments" in readme


def test_readme_final_test_numbers():
    readme = (ROOT / "README.md").read_text()
    final = json.loads((ROOT / "results" / "final_test.json").read_text())
    ci = final["share_recovered"]["model"]
    assert f"{site.pct(ci[0])} ({site.between(ci)})" in readme
    for name in ["average rates", "results only", "model", "closing odds"]:
        assert f"{final['scores'][name]['log_loss'][0]:.4f}" in readme
