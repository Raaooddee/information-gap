"""The Information Gap: free-data football forecasts measured against the betting market."""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
DB = ROOT / "data" / "gap.duckdb"

FIRST_SEASON = 2000  # seasons are named by the year they start: 2000 means 2000/01
SEALED_FROM = 2025  # 2025/26 is the final test and 2026/27 is live: not downloaded or loaded
DIVISIONS = {"E0": "Premier League", "E1": "Championship"}
