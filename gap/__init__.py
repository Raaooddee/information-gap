"""The Information Gap: free-data football forecasts measured against the betting market."""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
DB = ROOT / "data" / "gap.duckdb"

FIRST_SEASON = 2000  # seasons are named by the year they start: 2000 means 2000/01
TEST_SEASON = 2025  # the final test: opened once by gap/final_test.py
LIVE_SEASON = 2026  # in progress: used only for live forecasts, after the final test
DIVISIONS = {"E0": "Premier League", "E1": "Championship"}
