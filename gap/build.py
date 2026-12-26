"""Rebuild the clean database from raw files, then run every data check.

Usage: uv run python -m gap.build
"""

import csv
import sys

import duckdb
import pandas as pd

from gap import DB, RAW, ROOT, SEALED_FROM

SQL = ROOT / "sql"
COLUMNS = (
    "Date Time HomeTeam AwayTeam FTHG FTAG FTR HS AS HST AST HC AC HY AY HR AR "
    "BbAvH BbAvD BbAvA AvgH AvgD AvgA AvgCH AvgCD AvgCA "
    "B365H B365D B365A B365CH B365CD B365CA PSCH PSCD PSCA"
).split()


def read_raw(raw_dir):
    """Read every season as text. Some old files have stray trailing commas or odd encodings."""
    rows = []
    for path in sorted(raw_dir.glob("E?_*.csv")):
        division, start_year = path.stem.split("_")
        if int(start_year) >= SEALED_FROM:
            continue
        data = path.read_bytes()
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = data.decode("cp1252")
        for line, row in enumerate(csv.DictReader(text.splitlines()), start=2):
            values = [(row.get(c) or "").strip() or None for c in COLUMNS]
            if any(values):
                rows.append([division, int(start_year), line, *values])
    if not rows:
        sys.exit(f"No raw files in {raw_dir}. Run: uv run python -m gap.download")
    names = ["division", "start_year", "line", *COLUMNS]
    return pd.DataFrame(rows, columns=names).astype(dict.fromkeys(["division", *COLUMNS], "string"))


def build(raw_dir=RAW, db=DB):
    con = duckdb.connect(str(db))
    con.execute("SET threads = 2")
    raw = read_raw(raw_dir)
    con.register("raw_df", raw)
    con.execute("CREATE OR REPLACE TABLE raw_matches AS SELECT * FROM raw_df")
    con.unregister("raw_df")
    con.execute((SQL / "clean.sql").read_text())
    con.execute((SQL / "features.sql").read_text())
    return con


def run_checks(con):
    """Each file in sql/checks returns the bad rows. warn_* files report but do not fail."""
    return {
        path.stem: con.execute(path.read_text()).df() for path in sorted(SQL.glob("checks/*.sql"))
    }


def main():
    con = build()
    failed = False
    for name, bad in run_checks(con).items():
        warning = name.startswith("warn_")
        failed |= not warning and len(bad) > 0
        status = "ok  " if bad.empty else "WARN" if warning else "FAIL"
        print(f"{status} {name}: {len(bad)} rows")
        if len(bad):
            print(bad.head(12).to_string(index=False))
    print(con.sql("SELECT division, count(*) AS matches FROM matches GROUP BY 1 ORDER BY 1"))
    sys.exit(failed)


if __name__ == "__main__":
    main()
