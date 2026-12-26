# The Information Gap

**How close can a football forecast built only on free public data get to the betting market, and where does it fall short?**

**Answer:** about **82% of the way** (95% interval 76% to 88%) on 2,280 Premier League matches from 2019/20 to 2024/25, and **62%** (17% to 83%) on a locked final test season, 2025/26. The market is clearly better, and about 81% of its lead (68% to 94%) is already there days before kickoff, so late team news is not the main reason.

![Free data recovers 82% of the betting market's edge](docs/headline.svg)

0% means giving every match the same average chances. 100% means matching the market's closing odds. The locked final test came in lower; see below.

This is a forecasting and statistics project, not a betting tool.

**[See the live site](https://raaooddee.github.io/information-gap/)**

![The site, with kickoff times in UTC](docs/site.png)

## How it works

```mermaid
flowchart LR
  A[football-data.co.uk<br>results, stats, odds] -->|at most twice a week| B[Raw files<br>never edited]
  B --> C[(DuckDB<br>SQL cleaning)]
  C --> D{11 data checks}
  D --> E[Goals model<br>refit before each match day]
  F[openfootball<br>fixtures] --> G
  E --> G[Forecast saved and<br>timestamped before kickoff]
  G --> H[Scored after the match]
  H --> I[Static site]
```

The model gives each club an attack and a defense rating from goals scored and conceded. Recent matches count more, with weight halving every year. Two Poisson goal counts plus the Dixon-Coles adjustment give the chance of a home win, draw and away win. It never sees betting odds.

## Results, 2019/20 to 2024/25

Main metric: log loss, lower is better. All settings were chosen on seasons through 2018/19.

| Forecast | Log loss | Brier | RPS | Accuracy | Share of market's edge (95% interval) |
|---|---|---|---|---|---|
| Average rates | 1.0682 | 0.6469 | 0.2348 | 43.6% | 0% |
| Results only (Elo) | 0.9833 | 0.5839 | 0.2041 | 53.2% | 76% (69% to 82%) |
| **Goals model (shipped)** | **0.9762** | **0.5798** | **0.2022** | **53.0%** | **82% (76% to 88%)** |
| Everything free, blended | 0.9755 | 0.5790 | 0.2018 | 53.2% | 83% (77% to 88%) |
| Market, days before | 0.9599 | 0.5686 | 0.1969 | 55.3% | 96% (94% to 99%) |
| Market at kickoff | 0.9559 | 0.5656 | 0.1955 | 55.9% | 100% |

Intervals come from resampling whole weeks 10,000 times. Accuracy is shown because people ask for it, but it treats a 51% call and a 95% call as the same.

**Other findings**
- The gap to the market is 0.020 (0.013 to 0.027). It is 0.028 when there is no clear favorite, and we found no gap in the 255 matches with a huge favorite (-0.008, -0.034 to +0.017).
- Home advantage fell from 0.60 points per match in 2000/01 to 2009/10 to 0.36 since 2021/22. The drop's interval excludes zero.
- We expected the model to be slow to judge promoted clubs. The evidence from 51 clubs is inconclusive.
- Mixing 20% of the model into the closing odds makes them slightly worse, so we found no sign that it knows something the market doesn't.

## Locked final test, 2025/26

One season, 380 matches, hidden until the model was final and run once. The [plan and expectations](PREREGISTRATION.md) were written and [independently timestamped](PREREGISTRATION.md.ots) before that season's data was downloaded.

| Forecast | Log loss | Share of market's edge (95% interval) |
|---|---|---|
| Average rates | 1.0861 | 0% |
| Results only (Elo) | 1.0388 | 64% (20% to 86%) |
| **Goals model (shipped)** | **1.0406** | **62% (17% to 83%)** |
| Market at kickoff | 1.0128 | 100% |

- The model trailed the market by 0.028 (0.012 to 0.044), inside the 0.00 to 0.04 we expected, and it beat average rates.
- The 62% is lower than the 82% from earlier seasons. The ranges overlap, so this could be a hard season or a sign that 82% was a little flattering.
- Elo, which only sees results, did about as well as the shipped model.

## Key decisions

- **Simple model shipped.** A blend with a machine learning model won on the tuning seasons, but its lead on later seasons was 0.0007 (-0.0015 to +0.0027), which could be luck.
- **Benchmark:** average closing odds, margin removed with the power method. Proportional and Shin methods were compared and came out nearly the same. Pinnacle's odds were ruled out because the source says they are out of date from July 2025.
- **No future information.** Tests rewrite and delete future results and check that earlier features and ratings do not move. A deliberately planted leak must be caught.
- **A suspicious season was investigated.** The model matched the market in 2019/20. Hiding up to four weeks of recent results barely changed its score, which points to luck rather than a leak.

[DECISIONS.md](DECISIONS.md) has the full log, and [experiments.csv](experiments.csv) lists all 69 tuning experiments.

## What didn't work

- Gradient boosting was worse than the plain goals model on the tuning seasons.
- Replacing some goals with shots on target did not help.
- Rest days, promoted-club flags and match stage added nothing measurable. Ten-match form helped slightly.

## Limitations

- One league, and an average of bookmakers rather than one sharp price.
- One season has only 380 matches, so the final test and the live record have wide intervals.
- The choice of the simpler model used 2019/20 to 2024/25, so those results are not completely untouched.
- We can measure how much the market knows beyond the model, but not what it knows.

## Reproduce it

Needs [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run python -m gap.download   # 50 files, once
uv run python -m gap.build      # clean database plus data checks
uv run python -m gap.evaluate   # main results, under a minute
uv run python -m gap.chapters   # leak probe, promoted clubs, home advantage
uv run python -m gap.download --final && uv run python -m gap.final_test --verify   # recheck the final test
uv run python -m gap.tune       # optional: the full experiment log, a few minutes
uv run pytest                   # includes the data leak tests
```

## Credits

- Data: [football-data.co.uk](https://www.football-data.co.uk/), for personal and academic use. Raw files are not republished; `data/manifest.json` has their hashes. Fixtures: [openfootball](https://github.com/openfootball/football.json), public domain.
- Ideas: Dixon and Coles (1997); [Ley, Van de Wiele and Van Eetvelde](https://arxiv.org/abs/1705.09575) on goals models against bookmakers; [Wheatcroft](https://arxiv.org/abs/1908.08980) on scoring rules; Shin (1993) and Clarke, Kovalchik and Ingram (2017) on bookmaker margins. No code was copied.
