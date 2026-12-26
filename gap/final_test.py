"""Open the 2025/26 season once. Expectations were written first, in PREREGISTRATION.md.

Usage: uv run python -m gap.final_test           the one real run
       uv run python -m gap.final_test --verify  recompute later and compare with the saved result
"""

import json
import sys

from gap import ROOT, TEST_SEASON
from gap.build import build, run_checks
from gap.evaluate import RESULTS, evaluate, summary

SAVED = RESULTS / "final_test.json"


def main(verify=False):
    if SAVED.exists() and not verify:
        sys.exit("The final test has already been run. Use --verify to reproduce it.")
    if not (ROOT / "PREREGISTRATION.md").exists():
        sys.exit("Write down the expectations first.")
    con = build(db=":memory:", last=TEST_SEASON)
    if con.sql("SELECT max(start_year) FROM matches").fetchall() != [(TEST_SEASON,)]:
        sys.exit("The 2025/26 files are missing. Run: uv run python -m gap.download --final")
    # Data problems must be fixed before the scores are seen, not after.
    failed = {n: len(b) for n, b in run_checks(con).items() if len(b) and not n.startswith("warn_")}
    if failed:
        sys.exit(f"Data checks failed, so the test was not run: {failed}")
    if verify:
        saved = json.loads(SAVED.read_text())
        same = evaluate(con, TEST_SEASON, TEST_SEASON, "final_test_verify") == json.loads(
            json.dumps(saved), object_pairs_hook=restore_years)  # fmt: skip
        (RESULTS / "final_test_verify.json").unlink()
        sys.exit(0 if same else "The recomputed result differs from the saved one.")
    summary(evaluate(con, TEST_SEASON, TEST_SEASON, "final_test"))


def restore_years(pairs):
    """JSON turns the season keys into text."""
    return {int(k) if k.isdigit() else k: v for k, v in pairs}


if __name__ == "__main__":
    main("--verify" in sys.argv)
