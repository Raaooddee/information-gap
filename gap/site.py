"""Build the static site from the saved result files. No number on it is typed by hand.

Usage: uv run python -m gap.site   (writes site/)
"""

import json
import shutil
from datetime import UTC, datetime
from html import escape

from gap import ROOT
from gap.download import SESSIONS, next_download
from gap.evaluate import RESULTS
from gap.live import FORECASTS

OUT = ROOT / "site"
REPO = "https://github.com/Raaooddee/information-gap"
PAGES = [("index.html", "Forecasts"), ("record.html", "Track record"),
         ("misses.html", "Where it gets it wrong"), ("story.html", "How it works")]  # fmt: skip


def load(name):
    path = RESULTS / f"{name}.json"
    return json.loads(path.read_text()) if path.exists() else None


def pct(x):
    return f"{100 * x:.0f}%"


def between(ci, form=pct):
    return f"{form(ci[1])} to {form(ci[2])}"


def pts(x, places=3):
    return f"{x:+.{places}f}".replace("-", "\u2212")


def pts2(x):
    return pts(x, 2)


def page(file, title, body, live):
    nav = "".join(
        f'<a href="{f}"{" aria-current=page" if f == file else ""}>{name}</a>' for f, name in PAGES
    )
    updated = live["updated"] if live else ""
    late = live and live["matches_awaiting_results"] > 0
    notice = (
        f'<div class="notice"><p>Result data is running late: {live["matches_awaiting_results"]} '
        "played matches have no result yet, so newer forecasts may miss recent form.</p></div>"
        if late else ""
    )  # fmt: skip
    html = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(title)}</title>
<meta name="description" content="How close can free public data get to the football betting market? Forecasts locked before kickoff and scored in public.">
<link rel="icon" href="data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 16 16'><circle cx='8' cy='8' r='7' fill='%231f5fd0'/></svg>">
<link rel="stylesheet" href="style.css">
</head>
<body data-updated="{updated}" data-next="{next_download(SESSIONS, datetime.now(UTC)).isoformat()}">
<header><div class="wrap"><strong><a href="index.html">The Information Gap</a></strong><nav aria-label="Main">{nav}</nav></div></header>
<main class="wrap">
<div class="notice" id="stale" hidden><p>This page has not updated in over five days. Treat any forecast below as out of date.</p></div>
{notice}
{body}
</main>
<footer class="wrap">
<p>A forecasting and statistics project, not betting advice. Not connected to any league, club or bookmaker.</p>
<p>Results and odds: <a href="https://www.football-data.co.uk/">football-data.co.uk</a>. Fixtures: <a href="https://github.com/openfootball/football.json">openfootball</a>, public domain. <a href="{REPO}">Code and full method</a>.</p>
</footer>
<div id="tip" role="status" hidden></div>
<script src="page.js"></script>
</body>
</html>
"""
    (OUT / file).write_text(html)


def dot_rows(rows, low, high, reference, form, ticks):
    """Rows of (name, note, [value, low, high], color) on one shared scale."""

    def x(v):
        return f"{100 * (min(max(v, low), high) - low) / (high - low):.2f}%"

    out = []
    for name, note, ci, color in rows:
        width = f"calc({x(ci[2])} - {x(ci[1])})"
        tip = f"{name}: {form(ci[0])}, 95% interval {between(ci, form)}"
        out.append(
            f'<div class="row" style="--c:var(--{color})"><div class="name">{escape(name)}'
            f"<small>{escape(note)}</small></div>"
            f'<div class="track" tabindex="0" data-tip="{escape(tip)}" aria-label="{escape(tip)}" role="img">'
            f'<i class="ref" style="left:{x(reference)}"></i>'
            f'<i class="bar" style="left:{x(ci[1])};width:{width}"></i>'
            f'<i class="dot" style="left:{x(ci[0])}"></i></div>'
            f'<div class="value">{form(ci[0])}</div></div>'
        )
    scale = "".join(f"<span>{t}</span>" for t in ticks)
    return f'<div class="rows">{"".join(out)}<div class="scale">{scale}</div></div>'


def readme_chart(share, matches):
    """The headline chart as a standalone image for the README."""
    rows = [("Results only", share["results only"], "#6b7a72"),
            ("This model: results + goals", share["model"], "#1f5fd0"),
            ("Everything free we tried", share["everything"], "#6b7a72"),
            ("Betting market, days before", share["early odds"], "#d9480f")]  # fmt: skip

    def x(v):
        return 290 + 480 * v

    parts = [
        f'<path d="M{x(t)} 74V270" stroke="#d5ddd6"/><text x="{x(t)}" y="292" text-anchor="middle" class="s">{pct(t)}</text>'
        for t in (0, 0.25, 0.5, 0.75, 1)
    ]
    for i, (name, (mid, low, high), color) in enumerate(rows):
        y = 100 + 46 * i
        parts.append(
            f'<text x="272" y="{y + 5}" text-anchor="end">{name}</text>'
            f'<path d="M{x(0)} {y}H{x(mid):.1f}" stroke="{color}" stroke-width="12" opacity=".25"/>'
            f'<path d="M{x(low):.1f} {y}H{x(high):.1f}" stroke="{color}" stroke-width="2.5"/>'
            f'<circle cx="{x(mid):.1f}" cy="{y}" r="7" fill="{color}" stroke="#f7f9f6" stroke-width="2"/>'
            f'<text x="800" y="{y + 5}" class="b">{pct(mid)}</text>'
        )
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 870 350" font-family="Avenir Next, Segoe UI, Helvetica, Arial, sans-serif" font-size="15" fill="#14211b" role="img" aria-label="Share of the betting market's edge recovered by each kind of information">
<style>.s{{font-size:13px;fill:#52615a}}.b{{font-weight:700}}</style>
<rect width="870" height="350" rx="10" fill="#f7f9f6"/>
<text x="28" y="42" font-size="20" class="b">Free data recovers {pct(share["model"][0])} of the betting market's edge</text>
{"".join(parts)}
<text x="{x(0)}" y="312" text-anchor="middle" class="s">Average rates</text><text x="{x(1)}" y="312" text-anchor="middle" class="s">Market at kickoff</text>
<text x="28" y="336" class="s">Premier League, 2019/20 to 2024/25, {matches:,} matches. Lines are 95% intervals.</text>
</svg>
"""


def calibration_chart(calibration):
    def x(v):
        return 48 + 440 * v

    def y(v):
        return 456 - 440 * v

    parts = []
    for t in (0, 0.25, 0.5, 0.75, 1):
        parts.append(
            f'<path d="M{x(0)} {y(t)}H{x(1)}" stroke="var(--line)"/>'
            f'<text x="40" y="{y(t) + 4}" text-anchor="end">{pct(t)}</text>'
            f'<text x="{x(t)}" y="478" text-anchor="middle">{pct(t)}</text>'
        )
    parts.append(f'<path d="M{x(0)} {y(0)}L{x(1)} {y(1)}" stroke="var(--soft)" '
                 'stroke-width="1.5" stroke-dasharray="6 4"/>')  # fmt: skip
    for key, color, nudge in [("closing odds", "market", 5), ("model", "model", -5)]:
        for b in calibration[key]:
            mid, low, high = b["happened"]
            px = x(b["said"]) + nudge
            who = "Model" if key == "model" else "Market"
            tip = f"{who} said {pct(b['said'])}. It happened {pct(mid)} of {b['n']:,} times."
            parts.append(
                f'<g data-tip="{tip}" tabindex="0" role="img" aria-label="{tip}">'
                f'<path d="M{px:.1f} {y(low):.1f}V{y(high):.1f}" stroke="var(--{color})" stroke-width="2"/>'
                f'<circle cx="{px:.1f}" cy="{y(mid):.1f}" r="6" fill="var(--{color})" stroke="var(--page)" stroke-width="2"/></g>'
            )
    table = "".join(
        f"<tr><td>{'Model' if k == 'model' else 'Market'}</td><td>{pct(b['said'])}</td>"
        f"<td>{pct(b['happened'][0])}</td><td>{between(b['happened'])}</td><td>{b['n']:,}</td></tr>"
        for k in ("model", "closing odds") for b in calibration[k]
    )  # fmt: skip
    return f"""<figure class="square">
<div class="key"><span style="--c:var(--model)">Model</span><span style="--c:var(--market)">Betting market</span></div>
<svg viewBox="0 0 512 500" role="img" aria-label="Calibration chart: how often things happened against the chance given">{"".join(parts)}<text x="268" y="497" text-anchor="middle">Chance given before the match</text></svg>
<figcaption class="small">Height shows how often it happened. Dots on the dashed line are perfectly honest. Vertical lines are 95% intervals.</figcaption></figure>
<details><summary>See these numbers as a table</summary><div class="scroll"><table><tr><th>Forecast</th><th>Said</th><th>Happened</th><th>95% interval</th><th>Chances</th></tr>{table}</table></div></details>"""


def home_chart(by_season):
    years = sorted(by_season, key=int)
    top, bottom = 1.0, -0.2

    def x(i):
        return 44 + i * (640 / (len(years) - 1))

    def y(v):
        return 16 + 220 * (top - v) / (top - bottom)

    grid = "".join(
        f'<path d="M44 {y(t)}H684" stroke="var(--{"soft" if t == 0 else "line"})"/>'
        f'<text x="36" y="{y(t) + 4}" text-anchor="end">{t}</text>' for t in (0, 0.5, 1)
    )  # fmt: skip
    line = "M" + "L".join(f"{x(i):.1f} {y(by_season[s]):.1f}" for i, s in enumerate(years))
    dots = "".join(
        f'<circle data-tip="{s}/{(int(s) + 1) % 100:02d}: {by_season[s]:+.2f} points per match" tabindex="0" '
        f'cx="{x(i):.1f}" cy="{y(by_season[s]):.1f}" r="5" fill="var(--model)" stroke="var(--page)" stroke-width="2"/>'
        for i, s in enumerate(years)
    )  # fmt: skip
    labels = "".join(
        f'<text x="{x(i):.1f}" y="262" text-anchor="middle">{s}</text>'
        for i, s in enumerate(years) if i % 6 == 0
    )  # fmt: skip
    i = years.index("2020")
    note = f'<text x="{x(i) - 12:.1f}" y="{y(by_season["2020"]) + 5:.1f}" text-anchor="end">Empty stadiums</text>'
    return f"""<figure><svg viewBox="0 0 700 270" role="img" aria-label="Home advantage in points per match, by season">{grid}<path d="{line}" fill="none" stroke="var(--model)" stroke-width="2" stroke-linejoin="round"/>{dots}{labels}{note}</svg>
<figcaption class="small">Extra points per match for home teams over away teams, by the year each season began.</figcaption></figure>"""


def match_card(f):
    chances = [("home", f["p_home"], "model"), ("draw", f["p_draw"], "draw"), ("away", f["p_away"], "tint")]
    bar = "".join(f'<i style="flex:{p};background:var(--{c})"></i>' for _, p, c in chances)
    home, away = escape(f["home"]), escape(f["away"])
    return f"""<article class="match"><h3>{home} v {away}</h3>
<time class="small soft" data-kickoff datetime="{f["kickoff"]}">{f["kickoff"][:16].replace("T", " ")} UTC</time>
<div class="chances" aria-hidden="true">{bar}</div>
<div class="odds"><span><b>{pct(f["p_home"])}</b>{home}</span><span><b>{pct(f["p_draw"])}</b>Draw</span><span><b>{pct(f["p_away"])}</b>{away}</span></div>
<p class="soft">{escape(f["reason"])}</p></article>"""


def upcoming(live):
    """Everything forecast but not yet scored, soonest first."""
    if not live:
        return []
    closed = {(r["home"], r["away"]) for r in live["record"] + live["void"]}
    first = {}
    for path in sorted(FORECASTS.glob("*.json")):
        for f in json.loads(path.read_text())["forecasts"]:
            first.setdefault((f["home"], f["away"]), f)
    return sorted((f for k, f in first.items() if k not in closed), key=lambda f: f["kickoff"])


def index(dev, final, live):
    share = dev["share_recovered"]
    model = share["model"]
    cards = "".join(match_card(f) for f in upcoming(live))
    if not live:
        cards = "<p>Live forecasts have not started yet. They begin once the final test is done.</p>"
    elif not cards:
        cards = "<p>No matches in the next five days. New forecasts are added every Tuesday and Friday.</p>"
    else:
        cards = f'<div class="matches">{cards}</div>'
    ladder = dot_rows(
        [("Results only", "Who won, lost or drew", share["results only"], "other"),
         ("This model: results and goals", "Recent matches count more", share["model"], "model"),
         ("Everything free we tried", "Adds shots, form, rest and promotion", share["everything"], "other"),
         ("Betting market, days before", "Average odds, usually collected on Friday", share["early odds"], "market")],
        0.5, 1.0, 1.0, pct, ["50%", "75%", "100%"],
    )  # fmt: skip
    early = dev["gap_already_there_early"]
    tested = ""
    if final:
        s = final["share_recovered"]["model"]
        tested = (f'<p><b>Then we tested it on a hidden season.</b> In 2025/26 it got {pct(s[0])} of the way. '
                  f'One season is short, so the range is wide: {between(s)}. <a href="record.html">See the full test</a>.</p>')  # fmt: skip
    return f"""<h1>Free data gets you {pct(model[0])} of the way to the betting market.</h1>
<p class="lead">Bookmakers are the best public forecasters in football. This project builds a Premier League forecast from free data alone, then measures what it is still missing.</p>
<div class="pitch" role="img" aria-label="The model gets {pct(model[0])} of the way from average rates to the betting market, 95% interval {between(model)}">
<i class="half"></i><i class="circle"></i><i class="box a"></i><i class="box b"></i>
<span class="range" style="left:{100 * model[1]:.1f}%;width:{100 * (model[2] - model[1]):.1f}%"></span>
<span class="run" style="width:{100 * model[0]:.1f}%"></span><span class="ball" style="left:{100 * model[0]:.1f}%"></span>
<span class="tag" style="left:{100 * model[0]:.1f}%">{pct(model[0])}</span><span class="goal"></span></div>
<div class="ends"><span><b>Own goal line</b><br>Give every match the same average chances</span><span><b>The far goal line</b><br>The market at kickoff</span></div>
<p class="small soft" style="margin-top:14px">Shaded band: the 95% interval, {between(model)}. Based on {dev["matches"]:,} matches, 2019/20 to 2024/25.</p>
{tested}

<h2>Upcoming matches</h2>
<p>Each forecast is saved before kickoff and never changed. Results are added on Tuesdays and Fridays, not live.</p>
{cards}

<h2>What each kind of information is worth</h2>
<p>Most of the value comes from goals and results. Adding shots, form, rest and promotion status made no reliable difference.</p>
{ladder}
<p class="small soft">Dashed line: the market at kickoff. Lines show 95% intervals.</p>

<h2>The gap opens days before kickoff</h2>
<p class="lead">About {pct(early[0])} of what the market knows and the model doesn't is already in the odds days earlier.</p>
<p>So last-minute team news isn't the main reason the model falls short. The 95% interval is {between(early)}. The data can't say what the missing knowledge is. Transfers, injuries and player quality are likely candidates.</p>"""


def record(dev, final, live):
    parts = ['<h1 class="plain">Every forecast, locked before kickoff</h1>',
             '<p class="lead">The first forecast saved for a match is the one that counts. Late ones are thrown out, and missed ones are listed.</p>']  # fmt: skip
    if not live or not live["scored"]:
        parts.append("<p>No live forecasts have been scored yet. This page fills in as matches finish.</p>")
    else:
        m = live["model_log_loss"]
        parts.append(f"""<h2>Score so far</h2><p>{live["scored"]} matches scored. The model's average log loss is {m[0]:.3f} (lower is better). Giving every match the same average chances scores {live["average_rates_log_loss"][0]:.3f}.</p>""")
        if "gap_to_closing" in live:
            g = live["gap_to_closing"]
            verdict = (
                "The interval includes zero, so this could still be luck." if g[1] < 0 < g[2]
                else "The interval excludes zero." )  # fmt: skip
            parts.append(f'<p>On the {live["market_matches"]} matches with closing odds, the market scores {live["market_log_loss"][0]:.3f}. The model\'s gap is {pts(g[0])}, 95% interval {between(g, pts)}. {verdict}</p>')
        else:
            parts.append("<p>The market comparison appears after 20 matches. Before that it would be mostly noise.</p>")
        rows = "".join(
            f"<tr><td>{r['date']}</td><td>{escape(r['home'])} {r['score']} {escape(r['away'])}</td>"
            + "".join(f"<td>{'<b>' if r['result'] == o else ''}{pct(p)}{'</b>' if r['result'] == o else ''}</td>"
                      for p, o in zip(r["p"], "HDA", strict=True))
            + f"<td>{r['made_at'][:16].replace('T', ' ')}</td></tr>" for r in reversed(live["record"])
        )  # fmt: skip
        parts.append(f'<div class="scroll"><table><tr><th>Date</th><th>Match</th><th>Home</th><th>Draw</th><th>Away</th><th>Saved (UTC)</th></tr>{rows}</table></div><p class="small soft">Bold marks what happened.</p>')
    if live:
        for key, text in [("void", "Thrown out because they were saved after kickoff"), ("missed", "Missed: no forecast was saved in time")]:
            if live[key]:
                names = "; ".join(f"{escape(r['home'])} v {escape(r['away'])}, {r['date']}" for r in live[key])
                parts.append(f"<h3>{text}</h3><p>{names}</p>")
    parts.append(f"""<h2>How to check we didn't cheat</h2>
<p>Each batch of forecasts is a file in the <a href="{REPO}/tree/main/forecasts">public repository</a>. It is hashed and stamped through OpenTimestamps, an independent service, so changing one later would break its stamp. Tests also fail if a saved forecast is ever edited or deleted.</p>""")
    parts.append("<h2>The locked final test: 2025/26</h2>")
    if final:
        g, s = final["gap_to_closing"], final["share_recovered"]["model"]
        luck = ("The interval includes zero. One season is too short to separate the two, which is not the same as being as good as the market."
                if g[1] < 0 < g[2] else "The interval excludes zero.")  # fmt: skip
        parts.append(f"<p>The whole season was hidden until the model was final, and we wrote down what we expected first. The model then ran once on {final['matches']} matches.</p>")
        parts.append(score_table(final))
        parts.append(f"<p>Gap to the market: {pts(g[0])}, 95% interval {between(g, pts)}. {luck} The model recovered {pct(s[0])} of the market's edge, interval {between(s)}.</p>")
    else:
        parts.append(f'<p>Still sealed. The <a href="{REPO}/blob/main/PREREGISTRATION.md">model and our expectations</a> are already written down and timestamped. The result will appear here whatever it is.</p>')
    parts.append(f'<h2>Is it honest about its own doubt?</h2><p>When the model says 60%, it should happen about 60% of the time. These are the {dev["matches"]:,} matches from 2019/20 to 2024/25.</p>')
    parts.append(calibration_chart(dev["calibration"]))
    return "\n".join(parts)


def score_table(result):
    names = {"average rates": "Average rates", "results only": "Results only", "model": "This model",
             "everything": "Everything free we tried", "early odds": "Market, days before",
             "closing odds": "Market at kickoff"}  # fmt: skip
    rows = "".join(
        f"<tr><td>{label}</td>" + "".join(f"<td>{s[k][0]:.4f}</td>" for k in ("log_loss", "brier", "rps"))
        + f"<td>{100 * s['accuracy'][0]:.1f}%</td></tr>"
        for key, label in names.items() for s in [result["scores"][key]]
    )  # fmt: skip
    return f'<div class="scroll"><table><tr><th>Forecast</th><th>Log loss</th><th>Brier</th><th>RPS</th><th>Most likely result was right</th></tr>{rows}</table></div><p class="small soft">Lower is better for the first three.</p>'


def misses(dev, chapters, final):
    groups = dev["groups"]
    sections = []
    for title, options in groups.items():
        rows = [(name, f"{v['n']:,} matches", v["gap"], "model") for name, v in options.items()]
        sections.append(f"<h3>{title}</h3>" + dot_rows(rows, -0.04, 0.06, 0, pts, ["Model better", "", "Market better"]))
    huge = groups["Favorite strength"]["Huge favorite (75% or more)"]
    toss = groups["Favorite strength"]["No clear favorite (top chance under 45%)"]
    promoted = chapters["promoted"]
    rows = [(s["stage"], f"{s['n']} matches", s["model_minus_actual"], "model") for s in promoted["stages"]]
    home = chapters["home_advantage"]
    latest = ""
    if final:
        new = final["groups"]["Promoted clubs"]["Promoted club involved"]
        old = final["groups"]["Promoted clubs"]["No promoted club"]
        latest = (f"<p>The hidden 2025/26 test looked different: the gap was {pts(new['gap'][0])} in the {new['n']} matches with a promoted club, "
                  f"and {pts(old['gap'][0])} in the rest. That is one season and one of many comparisons, so it is a lead to follow, not a finding.</p>")  # fmt: skip
    first, last = home["periods"]["2000/01 to 2009/10"], home["periods"]["2021/22 to 2024/25"]
    draws = dev["draws"]
    return f"""<h1 class="plain">Where it gets it wrong</h1>
<p class="lead">The market is ahead almost everywhere. It leads clearly when there is no obvious favorite, and we found no lead when one side is a huge favorite.</p>
<h2>The gap by type of match</h2>
<p>Each dot is how far the model trails the market in log loss, the scoring rule used here. Right of the dashed line means the market did better. A line that crosses it could be luck.</p>
{"".join(sections)}
<p>With no clear favorite, the gap is {pts(toss["gap"][0])}. With a huge favorite it is {pts(huge["gap"][0])}, with an interval that includes zero and only {huge["n"]} matches. Most other groups overlap, so don't read much into their order. With this many comparisons, one or two can look special by chance.</p>
<h2>Draws</h2>
<p>The model gives draws a {100 * draws["model"]["predicted"]:.1f}% chance on average. They happened {100 * draws["actual"][0]:.1f}% of the time, 95% interval {between(draws["actual"], lambda v: f"{100 * v:.1f}%")}. That is close, but a draw is rarely the single most likely result, so accuracy makes every model look blind to them.</p>
<h2>Promoted clubs</h2>
<p>We expected the model to need months to judge newly promoted clubs. The evidence doesn't settle it. Across {promoted["clubs"]} promoted clubs since {promoted["seasons"][0]}/{promoted["seasons"][0] % 100 + 1:02d}, the model was slightly too generous at every stage, but every interval includes zero.</p>
{dot_rows(rows, -0.3, 0.3, 0, pts2, ["Too harsh", "", "Too generous"])}
<p class="small soft">Points per match the model expected, minus points actually won. Matches against another promoted club are left out.</p>
{latest}
<h2>Home advantage is shrinking</h2>
<p>Home teams used to earn {first["edge"][0]:.2f} more points per match than visitors (2000/01 to 2009/10). Since 2021/22 it is {last["edge"][0]:.2f}. The drop's 95% interval is {between([0, *home["change_first_to_last_period"][1:]], pts2)}, so it is unlikely to be luck.</p>
{home_chart(home["by_season"])}"""


def story(dev, chapters, final):
    s, share = dev["scores"], dev["share_recovered"]
    delay = chapters["delay_test_all"]
    everything = dev["everything_vs_model"]
    ending = (
        f"<p>The model ran once on that hidden season. It recovered {pct(final['share_recovered']['model'][0])} of the market's edge, with a 95% interval of {between(final['share_recovered']['model'])}. The <a href=\"record.html\">full result is here</a>.</p><p>That is lower than the {pct(share['model'][0])} from earlier seasons. One season is noisy, so the two ranges overlap, but I report the lower number because that is what the sealed test was for. A simpler version that only uses wins, draws and losses did about as well that year.</p>"
        if final else "<p>That season is still sealed. The result will be published here whatever it is.</p>"
    )  # fmt: skip
    return f"""<h1 class="plain">How close can free data get to the bookmakers?</h1>
<p class="lead">A five-minute read. No statistics needed.</p>
<h2>The best forecasters in football</h2>
<p>Bookmakers lose money when their prices are wrong. Their odds take in injuries, transfers, tactics and the opinions of thousands of people. That makes them very hard to beat, and I didn't expect to beat them.</p>
<p>I wanted to know something else. If you only have free public data, how much of what the market knows can you work out for yourself? And what is the rest made of?</p>
<h2>Turning odds into chances</h2>
<p>Odds hide a chance inside them, plus a margin for the bookmaker. If you add up the chances for a home win, a draw and an away win, you get more than 100%. I removed that extra to get the market's honest opinion.</p>
<h2>Scoring a forecast</h2>
<p>Suppose I say a team has a 70% chance and they lose. Was I wrong? Not necessarily: that should happen three times in ten. So counting correct picks is a poor test. It also treats a 51% call and a 95% call as the same.</p>
<p>I used a score called log loss. It looks at the chance you gave to what actually happened, and it punishes confident mistakes hard. Lower is better.</p>
<h2>A model that fits in one sentence</h2>
<p>Every club gets an attack rating and a defense rating, based on goals scored and conceded, with recent matches counting more. Put two clubs together, add home advantage, and you get the chance of every scoreline.</p>
<p>I also tried much more: shots on target, recent form, rest days, and machine learning. On older seasons a combination looked better. On newer seasons its lead shrank to {abs(everything[0]):.4f}, small enough to be luck. So I kept the simple one.</p>
<h2>What I found</h2>
<p>I set the zero mark at giving every match the same average chances, and 100% at the market's opinion at kickoff. Over {dev["matches"]:,} matches the simple model got <b>{pct(share["model"][0])}</b> of the way. Because football is noisy, the honest answer is a range: {between(share["model"])}.</p>
<p>The surprise was when the gap appears. I expected last-minute news, such as a star player missing, to explain most of it. But odds from days earlier already hold about {pct(dev["gap_already_there_early"][0])} of the market's lead. Whatever the market knows, it mostly knows early.</p>
<h2>Trying to prove myself wrong</h2>
<p>The easiest way to fool yourself is to let the future leak into the past. My tests rewrite future results and check that earlier forecasts don't move. I also planted a leak on purpose to make sure the tests catch one.</p>
<p>In one season, 2019/20, the model matched the market. That was suspicious, so I hid the most recent results from it. A leak would have made its skill collapse. Hiding four weeks of results barely changed its score, from {delay["0"]:.3f} to {delay["28"]:.3f} across six seasons. One good season was just luck.</p>
<h2>The sealed season</h2>
<p>I kept all of 2025/26 locked away and wrote down what I expected before opening it.</p>
{ending}
<h2>What this can't tell you</h2>
<p>It covers one league. The odds are an average across bookmakers, not one sharp price. I can measure how much the market knows beyond the model, but not exactly what it knows. And I compared a lot of settings on older seasons, which is why the later ones matter more.</p>
<h2>The numbers</h2>
{score_table(dev)}
<p>All settings were chosen on seasons through 2018/19. These scores are from 2019/20 to 2024/25. Accuracy barely separates forecasts that log loss separates clearly: the model picks the right result {100 * s["model"]["accuracy"][0]:.0f}% of the time, and the market {100 * s["closing odds"]["accuracy"][0]:.0f}%.</p>"""


def main():
    dev, chapters, final, live = (load(n) for n in ("development", "chapters", "final_test", "live"))
    if live:
        datetime.fromisoformat(live["updated"])  # stop here rather than publish a broken date
    shutil.rmtree(OUT, ignore_errors=True)
    shutil.copytree(ROOT / "web", OUT)
    page("index.html", "The Information Gap: free data against the betting market", index(dev, final, live), live)
    page("record.html", "Track record | The Information Gap", record(dev, final, live), live)
    page("misses.html", "Where it gets it wrong | The Information Gap", misses(dev, chapters, final), live)
    page("story.html", "How it works | The Information Gap", story(dev, chapters, final), live)
    if OUT == ROOT / "site":
        (ROOT / "docs").mkdir(exist_ok=True)
        (ROOT / "docs" / "headline.svg").write_text(readme_chart(dev["share_recovered"], dev["matches"]))
    print(f"Built {len(PAGES)} pages in {OUT}")


if __name__ == "__main__":
    main()
