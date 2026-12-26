"""A made-up league in the source's file format, so tests run without the real data."""

import csv
import random
import shutil
from datetime import date, timedelta

import pytest

from gap.build import COLUMNS, build

SEASONS = [2019, 2020, 2021]


def rounds(teams):
    """Circle method: everyone plays everyone home and away, once per round."""
    n = len(teams)
    ring = list(teams)
    first = []
    for r in range(n - 1):
        pairs = [(ring[i], ring[n - 1 - i]) for i in range(n // 2)]
        first.append(pairs if r % 2 else [(b, a) for a, b in pairs])
        ring = [ring[0], ring[-1], *ring[1:-1]]
    return first + [[(b, a) for a, b in pairs] for pairs in first]


def fake_row(rng, day, home, away):
    hg, ag = rng.choices(range(5), weights=[25, 34, 23, 12, 6], k=2)
    sot = [hg + rng.randint(0, 5), ag + rng.randint(0, 5)]
    row = {
        "Date": day.strftime("%d/%m/%Y"), "Time": "15:00", "HomeTeam": home, "AwayTeam": away,
        "FTHG": hg, "FTAG": ag, "FTR": "H" if hg > ag else "A" if ag > hg else "D",
        "HS": sot[0] + 4, "AS": sot[1] + 4, "HST": sot[0], "AST": sot[1],
        "HC": 5, "AC": 4, "HY": 1, "AY": 2, "HR": 0, "AR": 0,
    }  # fmt: skip
    for prefix in ["Avg", "AvgC", "B365", "B365C", "PSC"]:
        weights = [rng.uniform(1, 3) for _ in range(3)]
        for side, w in zip("HDA", weights, strict=True):
            row[prefix + side] = round(sum(weights) / w / 1.05, 2)
    return row


@pytest.fixture(scope="session")
def raw_template(tmp_path_factory):
    folder = tmp_path_factory.mktemp("raw")
    rng = random.Random(7)
    prem = [f"P{i:02d}" for i in range(20)]
    champ = [f"C{i:02d}" for i in range(24)]
    for year in SEASONS:
        for division, teams in [("E0", prem), ("E1", champ)]:
            with (folder / f"{division}_{year}.csv").open("w", newline="") as f:
                writer = csv.DictWriter(f, COLUMNS)
                writer.writeheader()
                for week, pairs in enumerate(rounds(teams)):
                    day = date(year, 8, 8) + timedelta(days=7 * week)
                    for home, away in pairs:
                        writer.writerow(fake_row(rng, day, home, away))
        prem, champ = prem[3:] + champ[:3], champ[3:] + prem[:3]
    return folder


@pytest.fixture
def raw(raw_template, tmp_path):
    """A private copy that a test may damage."""
    return shutil.copytree(raw_template, tmp_path / "raw")


@pytest.fixture
def con(raw_template):
    with build(raw_template, ":memory:") as connection:
        yield connection
