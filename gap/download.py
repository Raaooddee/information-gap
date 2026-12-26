"""Download finished seasons from football-data.co.uk into data/raw/.

The site allows personal and academic use with at most two light automated downloads a week,
so this script keeps a log and refuses a third session. Files already on disk are never
fetched again or changed.
"""

import hashlib
import json
import sys
import time
import urllib.request
from datetime import UTC, datetime, timedelta

from gap import DIVISIONS, FIRST_SEASON, RAW, ROOT, SEALED_FROM

URL = "https://www.football-data.co.uk/mmz4281/{code}/{division}.csv"
MAX_SESSIONS_PER_WEEK = 2
MANIFEST = ROOT / "data" / "manifest.json"  # file hashes only, safe to commit


def season_code(start_year):
    return f"{start_year % 100:02d}{(start_year + 1) % 100:02d}"


def recent_sessions(log, now):
    if not log.exists():
        return 0
    times = [datetime.fromisoformat(line) for line in log.read_text().split()]
    return sum(now - t < timedelta(days=7) for t in times)


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    wanted = [(y, d) for y in range(FIRST_SEASON, SEALED_FROM) for d in DIVISIONS]
    missing = [(y, d) for y, d in wanted if not (RAW / f"{d}_{y}.csv").exists()]
    if missing:
        log = RAW / "sessions.log"
        now = datetime.now(UTC)
        if recent_sessions(log, now) >= MAX_SESSIONS_PER_WEEK:
            sys.exit("Two download sessions already ran in the last 7 days. Try again later.")
        with log.open("a") as f:
            f.write(now.isoformat() + "\n")
        for year, division in missing:
            url = URL.format(code=season_code(year), division=division)
            request = urllib.request.Request(url, headers={"User-Agent": "academic-research"})
            with urllib.request.urlopen(request, timeout=30) as response:
                body = response.read()
            if b"HomeTeam" not in body[:2000]:
                sys.exit(f"{url} did not return a results file. Nothing was saved for it.")
            (RAW / f"{division}_{year}.csv").write_bytes(body)
            print(f"saved {division} {year}/{(year + 1) % 100:02d}")
            time.sleep(1)

    hashes = {
        f"{d}_{y}.csv": hashlib.sha256((RAW / f"{d}_{y}.csv").read_bytes()).hexdigest()
        for y, d in wanted
    }
    if not MANIFEST.exists():
        MANIFEST.write_text(json.dumps(hashes, indent=1) + "\n")
    changed = [n for n, h in json.loads(MANIFEST.read_text()).items() if hashes.get(n) != h]
    if changed:
        print("WARNING: these files differ from the ones behind the published results:", changed)
    print(f"{len(wanted)} files ready in {RAW}")


if __name__ == "__main__":
    main()
