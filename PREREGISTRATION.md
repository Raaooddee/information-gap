# Final test: written before opening 2025/26

Written 2026-12-26. At this point the 2025/26 and 2026/27 result files had not been downloaded.

**Model:** `goals-1` in `gap/final.py`: Poisson goals model, 365-day half-life, ridge 0.3,
Dixon-Coles rho -0.05, five years of Premier League and Championship results, refitted before each match day.

**Benchmark:** market-average closing odds, margin removed with the power method.

**Main metric:** log loss, and the share of the market's improvement over average rates that the
model also achieves. Brier score, ranked probability score and accuracy are also reported.
**Intervals:** 95%, resampling whole weeks 10,000 times.

**What we expect**
1. The model is worse than the closing odds. On 2019/20 to 2024/25 the gap was 0.020.
   For one season we expect a gap between 0.00 and 0.04.
2. The model beats average rates, with an interval that excludes zero.
3. The share recovered lands between 60% and 100%. Single seasons so far ranged from 64% to 102%.
4. With 380 matches the interval on the gap will be about 2.5 times wider than before, so it may
   include zero. That would mean "too few matches to tell", not "as good as the market".

**If the model beats the market,** we look for a leak or a bug before reporting it as real.

**Known limitation:** the author follows the league and knows roughly how 2025/26 went. No setting
was chosen using that knowledge; every setting comes from seasons through 2018/19, and the choice of
the simpler model comes from 2019/20 to 2024/25.

The test runs once, with `uv run python -m gap.final_test`. The result is reported whatever it is.
