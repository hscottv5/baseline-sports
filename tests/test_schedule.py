import csv
import io
from datetime import date

import pytest

from baseline_sports import schedule
from baseline_sports.cli import refresh_games
from baseline_sports.schedule import ScheduleError, cup_round, parse_schedule

FIELDS = ["game_date", "away_abbreviation", "home_abbreviation", "season_type", "notes_headline",
          "status_type_description"]


def text(*rows):
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerows([FIELDS, *rows])
    return out.getvalue()


def game(day="2025-12-16", away="NY", home="SA", kind="2", headline="", status="Final"):
    return [day, away, home, kind, headline, status]


@pytest.fixture(autouse=True)
def short_seasons(monkeypatch):
    monkeypatch.setattr(schedule, "MIN_GAMES", 1)


@pytest.mark.parametrize(("row", "expected"), [
    (game(), ("Regular Season", "NA", True)),
    (game(headline="NBA Paris Game"), ("Regular Season", "NA", True)),
    (game(headline="NBA Cup - Group Play"), ("NBA Cup", "Group Play", True)),
    (game(headline="NBA In-Season Tournament - Semifinals"), ("NBA Cup", "Semifinals", True)),
    (game(headline="NBA Cup Championship"), ("NBA Cup", "Championship", False)),
    (game(kind="5"), ("Play-In", "NA", False)),
    (game(kind="3", headline="West 1st Round - Game 5"), ("Playoffs", "West 1st Round", False)),
    (game(kind="3", headline="West Semifinals – Game 1"), ("Playoffs", "West Semifinals", False)),
])
def test_game_types(row, expected):
    [found] = parse_schedule("2025-26", text(row))
    assert (found.game_type, found.round, found.regular_season) == expected
    assert (found.game_date, found.matchup) == (date(2025, 12, 16), "NYK@SAS")


def test_postponed_game_and_its_makeup_are_two_rows():
    games = parse_schedule("2025-26", text(
        game(day="2026-01-08", status="Postponed"), game(day="2026-01-29")))
    assert [g.status for g in games] == ["Postponed", "Final"]


def test_all_star_games_are_left_out():
    games = parse_schedule("2025-26", text(game(), game(away="STARS", home="STRIPES")))
    assert len(games) == 1


def test_not_a_cup_game():
    assert cup_round("Makeup from Dec. 19") is None


@pytest.mark.parametrize("rows", [
    [game(headline="NBA Cup - Something New")],
    [game(kind="9")],
    [game(), game()],
    [],
])
def test_unexpected_schedule_is_refused(rows):
    with pytest.raises(ScheduleError):
        parse_schedule("2025-26", text(*rows))


class FakeSession:
    def __init__(self, body):
        self.body, self.status_code = body, 200

    def get(self, url, timeout):
        self.content = self.body.encode()
        return self


@pytest.mark.db
def test_refresh_replaces_a_season_and_a_bad_file_changes_nothing(conn):
    def stored():
        return conn.execute("SELECT matchup, status FROM game ORDER BY matchup").fetchall()

    def refresh(*rows):
        return refresh_games(conn, ["2025-26"], FakeSession(text(*rows)), out=lambda _: None)

    refresh(game(status="Scheduled"), game(away="BOS"))
    assert refresh(game()) == []
    assert stored() == [("NYK@SAS", "Final")]
    assert refresh(game(kind="9")) == ["2025-26"]
    assert stored() == [("NYK@SAS", "Final")]
