# The Information Gap

How much of the betting market's edge can free public football data recover, and what explains the rest?

Work in progress. This is a forecasting and statistics project, not a betting tool.

## Build the data

Needs [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run python -m gap.download   # finished seasons from football-data.co.uk, at most twice a week
uv run python -m gap.build      # clean database plus every data check
uv run pytest                   # includes the data leak tests
```

Match data comes from [football-data.co.uk](https://www.football-data.co.uk/), which allows personal
and academic use. The raw files are not republished here; `data/manifest.json` holds their hashes.
