"""Read the game schedule: which games are NBA Cup games, and which were postponed.

Data: SportsDataverse (sportsdataverse.org), CC BY 4.0.
"""

import csv
import io
import re
from dataclasses import astuple, dataclass
from datetime import date

from .fetch import FetchError, get_with_retries
from .parse import TEAMS
from .transform import NA

URL = ("https://github.com/sportsdataverse/sportsdataverse-data/releases/download/"
       "espn_nba_schedules/nba_schedule_{year}.csv")
CUP_NAMES = ("NBA Cup", "NBA In-Season Tournament")  # it was renamed after 2023-24
CUP_ROUNDS = ("Group Play", "Quarterfinals", "Semifinals", "Championship")
GAME_TYPES = {"2": "Regular Season", "3": "Playoffs", "5": "Play-In"}
ABBREVIATIONS = {"GS": "GSW", "NO": "NOP", "NY": "NYK", "SA": "SAS", "UTAH": "UTA", "WSH": "WAS"}
MIN_GAMES = 1200  # a full regular season is 1,230, so fewer means a cut-off file


class ScheduleError(ValueError):
    """The schedule does not look as expected, so none of it should be loaded."""


@dataclass(frozen=True)
class Game:
    season: str
    game_date: date
    matchup: str
    game_type: str
    round: str
    status: str
    regular_season: bool

    def values(self):
        return astuple(self)


def cup_round(headline):
    """'NBA Cup - Group Play' -> 'Group Play'. None if it is not a Cup game."""
    name = next((name for name in CUP_NAMES if headline.startswith(name)), None)
    if name is None:
        return None
    found = headline.removeprefix(name).strip(" -")
    if found not in CUP_ROUNDS:
        raise ScheduleError(f"unknown NBA Cup round: {headline!r}")
    return found


def parse_schedule(season, text):
    games, teams = {}, set(TEAMS.values())
    for row in csv.DictReader(io.StringIO(text)):
        away, home = (ABBREVIATIONS.get(row[key], row[key])
                      for key in ("away_abbreviation", "home_abbreviation"))
        if away not in teams or home not in teams:
            continue  # All-Star games
        if row["season_type"] not in GAME_TYPES:
            raise ScheduleError(f"unknown season type {row['season_type']!r}")
        game_type, headline = GAME_TYPES[row["season_type"]], row["notes_headline"].strip()
        round_ = cup_round(headline)
        if round_:
            game_type = "NBA Cup"
        elif game_type == "Playoffs":
            round_ = re.sub(r" [-–] Game \d.*$", "", headline)
        game = Game(
            season, date.fromisoformat(row["game_date"][:10]), f"{away}@{home}", game_type,
            round_ or NA, row["status_type_description"].strip() or NA,
            regular_season=game_type == "Regular Season"
            or (game_type == "NBA Cup" and round_ != "Championship"),
        )
        key = (game.game_date, game.matchup)
        if key in games:
            raise ScheduleError(f"{game.matchup} is listed twice on {game.game_date}")
        games[key] = game
    if len(games) < MIN_GAMES:
        raise ScheduleError(f"only {len(games)} games for {season}, so the file looks incomplete")
    return list(games.values())


def fetch_schedule(season, session):
    url = URL.format(year=int(season[:4]) + 1)
    response = get_with_retries(session, url)
    if response is None:
        raise FetchError(f"no schedule at {url}")
    return parse_schedule(season, response.content.decode("utf-8"))
