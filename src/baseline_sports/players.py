"""Give each player in the reports the NBA's own player ID.

The reports print names only, and spell some of them two ways: 'AJ Green' and 'A.J. Green',
'Jimmy Butler' and 'Jimmy Butler III'. Names are matched to the league's game rosters after
dropping accents, punctuation and suffixes.

Data: SportsDataverse (sportsdataverse.org), CC BY 4.0.
"""

import csv
import io
import re
import unicodedata

from .fetch import FetchError, get_with_retries

RELEASES = "https://github.com/sportsdataverse/sportsdataverse-data/releases/download/"
# Team rosters fill in players who were never on a game roster.
URLS = (RELEASES + "nba_stats_rosters/rosters_{year}.csv",
        RELEASES + "nba_stats_game_rosters/game_rosters_{year}.csv")
SUFFIXES = {"jr", "sr", "ii", "iii", "iv", "v"}

# Names the rosters do not have, or have under another first or last name.
ALIASES = {
    "Adama Bal": "1642380",
    "Alexandre Sarr": "1642259",  # Alex Sarr
    "Azuolas Tubelis": "1641773",
    "Carlton Carrington": "1642267",  # Bub Carrington
    "David Jones": "1642357",  # David Jones Garcia
    "Jeenathan Williams": "1631466",  # Nate Williams
    "Jordan Bell": "1628395",
    "Kenyon Martin Jr.": "1630231",  # KJ Martin
    "Skal Labissiere": "1627746",
}


def name_key(name):
    """'A.J. Green' -> 'aj green', 'Karim López' -> 'karim lopez', 'Jimmy Butler III' -> ..."""
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    words = re.sub(r"[^a-z ]", "", plain.replace("-", " ")).split()
    while len(words) > 2 and words[-1] in SUFFIXES:
        words.pop()
    return " ".join(words)


class Directory:
    """Every known player: names to IDs, and IDs to one name each."""

    def __init__(self):
        self.names = {}  # player ID -> name, latest season wins
        self._ids = {}  # (name key, season or None) -> set of player IDs
        self._aliases = {name_key(name): player_id for name, player_id in ALIASES.items()}

    def add(self, season, player_id, name):
        self.names[player_id] = name
        for key in ((name_key(name), season), (name_key(name), None)):
            self._ids.setdefault(key, set()).add(player_id)

    def find(self, name, season):
        """Return the player's ID, or None if nobody, or more than one player, fits."""
        key = name_key(name)
        for ids in (self._ids.get((key, season)), self._ids.get((key, None))):
            if ids and len(ids) == 1:
                return next(iter(ids))
            if ids:
                return None
        player_id = self._aliases.get(key)
        if player_id:
            self.names.setdefault(player_id, name)
        return player_id


def read_roster(directory, season, text):
    count = 0
    for row in csv.DictReader(io.StringIO(text)):
        name = row["player"] if "player" in row else f"{row['first_name']} {row['last_name']}"
        name, player_id = " ".join(name.split()), row["player_id"].strip()
        if name and player_id.isdigit():
            directory.add(season, player_id, name)
            count += 1
    return count


def fetch_players(seasons, session):
    directory = Directory()
    for season in sorted(seasons):
        for url in (url.format(year=int(season[:4]) + 1) for url in URLS):
            response = get_with_retries(session, url)
            if response is None:
                raise FetchError(f"no roster at {url}")
            if not read_roster(directory, season, response.content.decode("utf-8")):
                raise FetchError(f"no players in {url}")
    return directory
