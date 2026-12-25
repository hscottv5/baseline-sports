"""Read the game schedule: which games are NBA Cup games, and which were postponed.

Data: SportsDataverse (sportsdataverse.org), CC BY 4.0.

Used by `baseline games`. The injury reports do not say what kind of game each one is, so that comes
from here. Saved by db.load_games.
"""

import csv
import io
import re
from dataclasses import astuple, dataclass
from datetime import date

from .fetch import FetchError, get_with_retries
from .parse import TEAMS
from .transform import NA

# Where the schedule files are.
URL = ("https://github.com/sportsdataverse/sportsdataverse-data/releases/download/"
       "espn_nba_schedules/nba_schedule_{year}.csv")
# The names and rounds of the NBA Cup, and the game type each code in the file stands for.
CUP_NAMES = ("NBA Cup", "NBA In-Season Tournament")  # it was renamed after 2023-24
CUP_ROUNDS = ("Group Play", "Quarterfinals", "Semifinals", "Championship")
GAME_TYPES = {"2": "Regular Season", "3": "Playoffs", "5": "Play-In"}
# ESPN's team codes that differ from the ones in the injury reports.
ABBREVIATIONS = {"GS": "GSW", "NO": "NOP", "NY": "NYK", "SA": "SAS", "UTAH": "UTA", "WSH": "WAS"}
MIN_GAMES = 1200  # a full regular season is 1,230, so fewer means a cut-off file


# The error for a schedule file that cannot be trusted.
class ScheduleError(ValueError):
    """The schedule does not look as expected, so none of it should be loaded."""


# One finished row of the game table. The fields are in the same order as the columns.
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


# Work out from a game's headline whether it is a Cup game, and which round.
def cup_round(headline):
    """'NBA Cup - Group Play' -> 'Group Play'. None if it is not a Cup game."""
    # Does the headline start with one of the Cup's names?
    name = next((name for name in CUP_NAMES if headline.startswith(name)), None)
    if name is None:
        return None
    # What follows the name is the round. A round we do not know stops the load.
    found = headline.removeprefix(name).strip(" -")
    if found not in CUP_ROUNDS:
        raise ScheduleError(f"unknown NBA Cup round: {headline!r}")
    return found


# Turn one season's file into Game rows.
def parse_schedule(season, text):
    """Turn the CSV into Games. Refuse the whole file if any of it looks wrong."""
    games, teams = {}, set(TEAMS.values())
    for row in csv.DictReader(io.StringIO(text)):
        # Use the reports' team codes, so that the two tables can be joined on matchup.
        away, home = (ABBREVIATIONS.get(row[key], row[key])
                      for key in ("away_abbreviation", "home_abbreviation"))
        if away not in teams or home not in teams:
            continue  # All-Star games
        # Read the game type. A new code in the file stops the load, so it is not mislabeled.
        if row["season_type"] not in GAME_TYPES:
            raise ScheduleError(f"unknown season type {row['season_type']!r}")
        game_type, headline = GAME_TYPES[row["season_type"]], row["notes_headline"].strip()
        # The file calls a Cup game a regular season game. Only the headline tells them apart.
        round_ = cup_round(headline)
        if round_:
            game_type = "NBA Cup"
        elif game_type == "Playoffs":
            # 'West 1st Round - Game 5' -> 'West 1st Round'
            round_ = re.sub(r" [-–] Game \d.*$", "", headline)
        # Build the row.
        game = Game(
            season, date.fromisoformat(row["game_date"][:10]), f"{away}@{home}", game_type,
            round_ or NA, row["status_type_description"].strip() or NA,
            # The league counts every Cup game in the standings except the championship.
            regular_season=game_type == "Regular Season"
            or (game_type == "NBA Cup" and round_ != "Championship"),
        )
        # The same two teams cannot play twice on one day.
        key = (game.game_date, game.matchup)
        if key in games:
            raise ScheduleError(f"{game.matchup} is listed twice on {game.game_date}")
        games[key] = game
    # A file with too few games was probably cut off.
    if len(games) < MIN_GAMES:
        raise ScheduleError(f"only {len(games)} games for {season}, so the file looks incomplete")
    return list(games.values())


# Download one season's schedule. This is the function `baseline games` calls.
def fetch_schedule(season, session):
    """Download and read one season. The files are named after the year a season ends."""
    url = URL.format(year=int(season[:4]) + 1)
    response = get_with_retries(session, url)
    if response is None:
        raise FetchError(f"no schedule at {url}")
    return parse_schedule(season, response.content.decode("utf-8"))
