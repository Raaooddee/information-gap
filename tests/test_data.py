"""The clean build, and proof that each check catches the damage it is meant to catch."""

from datetime import UTC, date, datetime, timedelta

import pytest

from gap.build import build, run_checks
from gap.download import next_download, recent_sessions, season_code


def failing(con):
    return {name for name, bad in run_checks(con).items() if len(bad)}


def test_good_data_passes_every_check(con):
    assert failing(con) == set()
    assert con.sql("SELECT count(*) FROM features").fetchall() == [(3 * 380,)]


def test_hand_worked_features(con):
    """Recompute one team's form in plain Python and compare it with the SQL."""
    rows = con.execute("""SELECT match_id, points, goals_for FROM team_matches
                          WHERE team = 'P10' ORDER BY match_date""").fetchall()
    match_id = rows[25][0]
    points, goals, played = con.execute(
        "SELECT points10, goals_for10, played_this_season FROM team_history "
        "WHERE team = 'P10' AND match_id = ?", [match_id]).fetchone()  # fmt: skip
    assert points == pytest.approx(sum(r[1] for r in rows[15:25]) / 10)
    assert goals == pytest.approx(sum(r[2] for r in rows[15:25]) / 10)
    assert played == 25


def test_promoted_flag(con):
    promoted = "SELECT team FROM promoted WHERE start_year = {} AND {} ORDER BY 1"
    assert con.sql(promoted.format(2020, "is_promoted")).fetchall() == [
        ("C00",),
        ("C01",),
        ("C02",),
    ]
    assert len(con.sql(promoted.format(2019, "is_promoted IS NULL")).fetchall()) == 20


DAMAGE = {
    "duplicate_matches": lambda lines: [*lines, lines[5]],
    "missing_matches": lambda lines: [lines[0], lines[1].replace(",P", ",Q", 1), *lines[2:]],
    "season_size": lambda lines: lines[:5] + lines[6:],
    "team_names_across_seasons": lambda lines: [ln.replace("P10", "P-10") for ln in lines],
    "bad_dates": lambda lines: [lines[0], "31/02/2020" + lines[1][10:], *lines[2:]],
    "two_matches_same_day": lambda lines: [ln.replace("15/08/2020", "08/08/2020") for ln in lines],
    "bad_results": lambda lines: [lines[0], swap_result(lines[1]), *lines[2:]],
    "impossible_odds": lambda lines: [lines[0], lines[1].rsplit(",", 1)[0] + ",0.9", *lines[2:]],
}


def swap_result(line):
    cells = line.split(",")
    cells[6] = "A" if cells[6] != "A" else "H"
    return ",".join(cells)


@pytest.mark.parametrize("check", DAMAGE)
def test_check_catches_damage(raw, check):
    path = raw / "E0_2020.csv"
    path.write_text("\n".join(DAMAGE[check](path.read_text().splitlines())))
    with build(raw, ":memory:") as con:
        assert check in failing(con)


def test_sealed_seasons_are_never_loaded(raw):
    for year in (2025, 2026):
        (raw / f"E0_{year}.csv").write_bytes((raw / "E0_2021.csv").read_bytes())
    with build(raw, ":memory:") as con:
        assert con.sql("SELECT max(start_year) FROM matches").fetchall() == [(2021,)]


def test_old_file_quirks(raw):
    """Two-digit years, stray trailing commas, blank rows and a non-UTF-8 byte."""
    path = raw / "E0_2019.csv"
    text = path.read_text().replace("/2019,", "/19,").replace("/2020,", "/20,")
    lines = [line + ",,," for line in text.splitlines()] + ["," * 40]
    path.write_bytes("\n".join(lines).encode() + b"\n,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,\xa0")
    with build(raw, ":memory:") as con:
        assert failing(con) == set()


def test_download_limit_and_season_names(tmp_path):
    assert [season_code(y) for y in (2000, 2009, 2024)] == ["0001", "0910", "2425"]
    now = datetime(2027, 1, 10, tzinfo=UTC)
    log = tmp_path / "sessions.log"
    assert recent_sessions(log, now) == 0
    log.write_text("".join(f"{(now - timedelta(days=d)).isoformat()}\n" for d in (1, 6, 8)))
    assert recent_sessions(log, now) == 2


def test_twice_weekly_schedule_is_never_blocked_by_start_times(tmp_path):
    log = tmp_path / "sessions.log"
    log.write_text("2026-12-26T16:04:00+00:00\n2026-12-26T16:34:00+00:00\n")
    assert next_download(log, datetime(2026, 12, 27, tzinfo=UTC)).date() == date(2027, 1, 5)
    # Last Friday's run started late. This Friday's is on time and must still be allowed.
    log.write_text("2027-01-08T07:40:00+00:00\n2027-01-12T07:30:00+00:00\n")
    assert recent_sessions(log, datetime(2027, 1, 14, 23, tzinfo=UTC)) == 2
    assert next_download(log, datetime(2027, 1, 12, 8, tzinfo=UTC)).date() == date(2027, 1, 15)
