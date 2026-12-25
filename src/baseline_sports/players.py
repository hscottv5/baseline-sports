"""Give each player in the reports the NBA's own player ID.

The reports print names only, and spell some of them two ways: 'AJ Green' and 'A.J. Green',
'Jimmy Butler' and 'Jimmy Butler III'. Names are matched to the league's game rosters after
dropping accents, punctuation and suffixes.

Data: SportsDataverse (sportsdataverse.org), CC BY 4.0.

Used by `baseline ids`. fetch_players builds a Directory from the rosters, and db.assign_ids asks it
for the ID of each name.
"""

import csv
import io
import re
import unicodedata

from .fetch import FetchError, get_with_retries

# Where the roster files are.
RELEASES = "https://github.com/sportsdataverse/sportsdataverse-data/releases/download/"
# Team rosters fill in players who were never on a game roster.
URLS = (RELEASES + "nba_stats_rosters/rosters_{year}.csv",
        RELEASES + "nba_stats_game_rosters/game_rosters_{year}.csv")
# Endings that some reports print and others leave out.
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


# Boil a name down to a plain form, so that two spellings of it match.
def name_key(name):
    """'A.J. Green' -> 'aj green', 'Karim López' -> 'karim lopez', 'Jimmy Butler III' -> ..."""
    # Split each accented letter into letter and accent, then drop the accent.
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    # Keep only letters and spaces, and split into words.
    words = re.sub(r"[^a-z ]", "", plain.replace("-", " ")).split()
    # Never shorten a name to one word.
    while len(words) > 2 and words[-1] in SUFFIXES:
        words.pop()
    return " ".join(words)


# The lookup from names to player IDs.
class Directory:
    """Every known player: names to IDs, and IDs to one name each."""

    def __init__(self):
        # Three lookups: ID to name, name to IDs, and the names matched by hand.
        self.names = {}  # player ID -> name, latest season wins
        self._ids = {}  # (name key, season or None) -> set of player IDs
        self._aliases = {name_key(name): player_id for name, player_id in ALIASES.items()}

    # Add one player from a roster.
    def add(self, season, player_id, name):
        self.names[player_id] = name
        # Filed twice: under the season, and under no season for a search across all of them.
        for key in ((name_key(name), season), (name_key(name), None)):
            self._ids.setdefault(key, set()).add(player_id)

    # Look up one name from a report. Two players with the same name give no answer, not a guess.
    def find(self, name, season):
        """Return the player's ID, or None if nobody, or more than one player, fits."""
        key = name_key(name)
        # The player's own season first, which settles most shared names. Then any season.
        for ids in (self._ids.get((key, season)), self._ids.get((key, None))):
            if ids and len(ids) == 1:
                return next(iter(ids))
            if ids:
                return None
        # Last, the list above, made by hand.
        player_id = self._aliases.get(key)
        if player_id:
            self.names.setdefault(player_id, name)
        return player_id


# Read one roster file into the directory.
def read_roster(directory, season, text):
    """Add everyone in one CSV to the directory. Return how many there were."""
    count = 0
    for row in csv.DictReader(io.StringIO(text)):
        # The two kinds of file name their columns differently.
        name = row["player"] if "player" in row else f"{row['first_name']} {row['last_name']}"
        name, player_id = " ".join(name.split()), row["player_id"].strip()
        # Skip lines without a name or a proper ID.
        if name and player_id.isdigit():
            directory.add(season, player_id, name)
            count += 1
    return count


# Build the whole directory. This is the function `baseline ids` calls.
def fetch_players(seasons, session):
    """Download both kinds of roster for every season, oldest first."""
    directory = Directory()
    for season in sorted(seasons):
        for url in (url.format(year=int(season[:4]) + 1) for url in URLS):
            # A missing or empty roster stops the run, because players would lose their IDs.
            response = get_with_retries(session, url)
            if response is None:
                raise FetchError(f"no roster at {url}")
            if not read_roster(directory, season, response.content.decode("utf-8")):
                raise FetchError(f"no players in {url}")
    return directory
