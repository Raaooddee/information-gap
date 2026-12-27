"""Download results from football-data.co.uk into data/raw/.

The site allows personal and academic use with at most two light automated downloads a week,
so this script keeps a log and refuses a third session. Finished seasons are fetched once and
never changed. The live season is fetched again each time, because it grows.

Usage: uv run python -m gap.download             seasons through 2024/25
       uv run python -m gap.download --final     adds the 2025/26 final test season
       uv run python -m gap.download --live      recent seasons plus the one in progress
"""

import hashlib
import json
import sys
import time
import urllib.request
from datetime import UTC, datetime, timedelta

from gap import DIVISIONS, FIRST_SEASON, LIVE_SEASON, RAW, ROOT, TEST_SEASON
from gap.final import GOALS_YEARS

URL = "https://www.football-data.co.uk/mmz4281/{code}/{division}.csv"
MAX_SESSIONS_PER_WEEK = 2
SESSIONS = ROOT / "data" / "sessions.log"  # committed, so every machine shares one count
LIMIT_REACHED = 75  # exit code that tells the scheduled job to skip, not fail
MANIFEST = ROOT / "data" / "manifest.json"  # file hashes only, safe to commit


def season_code(start_year):
    return f"{start_year % 100:02d}{(start_year + 1) % 100:02d}"


def recent_sessions(log, now):
    if not log.exists():
        return 0
    # Whole days, so a run starting minutes earlier than last week's is not blocked by it.
    days = [datetime.fromisoformat(line).date() for line in log.read_text().split()]
    return sum(now.date() - d < timedelta(days=7) for d in days)


def next_download(log, now):
    """When the Tuesday and Friday job in live.yml can next fetch results."""
    run = now.replace(hour=7, minute=17, second=0, microsecond=0)
    while (run <= now or run.weekday() not in (1, 4)
           or recent_sessions(log, run) >= MAX_SESSIONS_PER_WEEK):  # fmt: skip
        run += timedelta(days=1)
    return run


def wanted_seasons(mode):
    if mode == "--live":
        return range(LIVE_SEASON - GOALS_YEARS, LIVE_SEASON + 1)
    return range(FIRST_SEASON, TEST_SEASON + (mode == "--final"))


def fetch(url):
    request = urllib.request.Request(url, headers={"User-Agent": "academic-research"})
    with urllib.request.urlopen(request, timeout=30) as response:
        body = response.read()
    if b"HomeTeam" not in body[:2000]:
        sys.exit(f"{url} did not return a results file. Nothing was saved for it.")
    return body


def check_manifest(files):
    """Record each finished season's hash once, then warn if a later download differs."""
    known = json.loads(MANIFEST.read_text()) if MANIFEST.exists() else {}
    hashes = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
    changed = [name for name, h in hashes.items() if known.get(name, h) != h]
    if changed:
        print("WARNING: these files differ from the ones behind the published results:", changed)
    MANIFEST.write_text(json.dumps({**hashes, **known}, indent=1, sort_keys=True) + "\n")


def main(mode=None):
    RAW.mkdir(parents=True, exist_ok=True)
    wanted = [(y, d, RAW / f"{d}_{y}.csv") for y in wanted_seasons(mode) for d in DIVISIONS]
    needed = [w for w in wanted if w[0] == LIVE_SEASON or not w[2].exists()]
    if needed:
        now = datetime.now(UTC)
        if recent_sessions(SESSIONS, now) >= MAX_SESSIONS_PER_WEEK:
            print("Two download sessions already ran in the last 7 days. Try again later.")
            sys.exit(LIMIT_REACHED)
        with SESSIONS.open("a") as f:
            f.write(now.isoformat() + "\n")
        for year, division, path in needed:
            path.write_bytes(fetch(URL.format(code=season_code(year), division=division)))
            print(f"saved {division} {year}/{(year + 1) % 100:02d}")
            time.sleep(1)
    check_manifest([path for year, _, path in wanted if year != LIVE_SEASON])
    print(f"{len(wanted)} files ready in {RAW}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)
