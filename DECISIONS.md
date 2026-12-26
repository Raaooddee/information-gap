# Decisions

Newest last. Entries are added, not rewritten.

## 2026-12-26: Plan
- **Question:** what share of the market's improvement over average rates can free data recover?
- **Main metric:** log loss. Brier score, ranked probability score and accuracy are always reported too.
- **Benchmark:** market-average closing odds with the margin removed. Not Pinnacle: the source says its
  Pinnacle odds are out of date from 23 July 2025, which covers the final test season.
- **Splits:** tune through 2018/19; measure the gap on 2019/20 to 2024/25; 2025/26 is the final test,
  opened once; 2026/27 stays sealed until the model is locked, then live forecasts only.
- **How the seal works:** `SEALED_FROM` in `gap/__init__.py` stops the scripts downloading or loading
  2025/26 onwards. It changes only after the final model is written down here.
- **Main model sees no odds.** Any version that does is labelled separately.

## 2026-12-26: Data
- The Championship is loaded as well, so promoted teams arrive with a history.
- Features use only earlier match days. Matches on the same day never inform each other.
- The features in `sql/features.sql` are candidates. Which ones the model uses is decided later.
