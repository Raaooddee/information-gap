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

## 2026-12-26: Choices made while tuning (seasons through 2018/19 only)
- **Margin removal:** the power method. It had the lowest log loss of three methods on both sets of
  older odds, though the differences are small.
- **Rule for the final model, written before computing any intervals:** start from the goals model.
  Ship something more complex only if its log loss is lower and the 95% interval of the paired
  difference, resampled by week, excludes zero.
- **Final model chosen by that rule:** a 50/50 geometric blend of (a) the goals model with the
  Dixon-Coles adjustment and (b) a regularized logistic regression on all feature groups. On the
  tuning seasons it beats the goals model by 0.0025 [0.0007, 0.0044]. The logistic model alone does
  not (0.0008 [-0.0029, +0.0044]). The blend was picked on the same seasons as that interval, so it
  is somewhat flattering; 2019/20 onwards is the fair check. Settings are in `gap/final.py`.
- **Not tried:** a full Bayesian state-space model. The ridge penalty already does the job of a
  normal prior, and no single idea moved log loss by more than a few thousandths.

## 2026-12-26: Fixed before looking at 2019/20 to 2024/25
- Breakdowns: favourite strength, season stage, promoted club involved, big match (both clubs in last
  season's top six), and closed-door matches. All are known before kickoff. Grouping by the result
  itself (for example "matches that were drawn") is avoided because it rewards bad forecasts.

## 2026-12-26: Final model changed to the plain goals model
- On 2019/20 to 2024/25 the blend was only 0.0007 better than the goals model, interval
  [-0.0027, +0.0015]. The gain seen while tuning did not repeat, so the simpler model ships. This
  used the 2019/20 to 2024/25 seasons for a choice; the 2025/26 final test is still unopened.
- One season, 2019/20, had the model level with the market. That was treated as a possible leak and
  checked (see `gap/chapters.py`, "delay" test).

## 2026-12-26: Live record rules
- The first saved forecast for a match counts. Forecasts saved after kickoff are void, missed matches are listed.
- The market comparison appears only after 20 scored matches, and only as an average, because the source does
  not allow republishing its odds.
- The scheduled job stays off until the repository variables LIVE and PUBLISH are set to "true".

## 2026-12-26: Data fix made before the final test ran
- The first attempt stopped before scoring because one 2025/26 Championship match had an impossible
  Pinnacle price. It was blanked. The test uses neither Pinnacle odds nor Championship odds, and no
  2025/26 score had been computed at that point.

## 2026-12-26: Final test result and launch
- Run once: 62% of the market's edge recovered [17%, 83%], gap 0.028 [0.012, 0.044]. Expectations 1 to 3
  held. The interval on the gap did not include zero, so the market was clearly better. The model is not
  being changed in response.
- Both download sessions for this week were used on 26 December, so the first batch of live forecasts
  looks ten days ahead instead of five. Automatic updates start on 5 January 2027. Hiding even 28 days of
  results cost little on past seasons.

## 2026-12-27: Clearer result dates, and a fix to the download limit
- Played matches now show the date their result is due, instead of only "result pending".
- The limit of two downloads a week counted to the second, so a run starting minutes earlier than the one
  a week before would have been skipped. It now counts calendar days: still at most two in any seven.
