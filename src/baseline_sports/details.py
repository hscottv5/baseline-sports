"""Find each player's birth date, size, position, college, draft pick and experience.

Everything is matched on the NBA's player ID, never on the name. Size, position and experience
change, so the latest roster a player was on wins.

Data: SportsDataverse (sportsdataverse.org), CC BY 4.0.

Used by `baseline players`. fetch_details downloads the files, combine picks each player's values,
and db.save_details stores them.
"""

import csv
import io
from dataclasses import astuple, dataclass, replace
from datetime import datetime

from .fetch import FetchError, get_with_retries
from .players import RELEASES
from .transform import NA

# Where the roster and draft files are.
ROSTER_URL = RELEASES + "nba_stats_rosters/rosters_{year}.csv"
GAME_ROSTER_URL = RELEASES + "nba_stats_game_rosters/game_rosters_{year}.csv"
DRAFT_URL = RELEASES + "nba_stats_draft/draft_{year}.csv"
# The first draft on file is 1996. Nobody in the reports is older, so no pick means undrafted.
FIRST_YEAR = 1997  # files are named after the year a season ends
COLLEGE = "College/University"  # how the draft file marks one

# The rosters give the last school or club. These are clubs of players who were not drafted, or
# whom the draft file calls college players.
CLUBS = {
    "Adelaide", "Baskonia", "Bayern Munich", "Brose Bamberg", "Bursaspor", "CSKA Moscow",
    "Cairns, Australia", "Crvena zvezda", "FC Barcelona", "Fenerbahce", "G League Ignite",
    "Maccabi Tel Aviv", "Madrid (ESP)", "Murcia", "Overtime Elite", "Real Madrid", "Sydney Kings",
    "Victoria Libertas", "Yokohama B-Corsairs (Japan)",
}
# One spelling for each college that the files spell several ways.
COLLEGES = {
    "Cal-Santa Barbara": "California-Santa Barbara", "California-Los Angeles": "UCLA",
    "Campbell University": "Campbell",
    "Illinois-Urbana-Champaign": "Illinois", "Louisana-Lafayette": "Louisiana-Lafayette",
    "Miami (FL)": "Miami", "Nevada-Reno": "Nevada", "Saint Joseph's": "St. Joseph's (PA)",
    "Saint Mary's": "St. Mary's", "Southern California": "USC", "St. John's (NY)": "St. John's",
    "St. John's, N.Y.": "St. John's", "St. Mary's (CA)": "St. Mary's",
    "St. Mary's College": "St. Mary's", "Texas Christian": "TCU", "UCONN": "Connecticut",
    "University of Nebraska-Lincoln": "Nebraska", "University of Texas at Austin": "Texas",
    "Va Commonwealth": "Virginia Commonwealth", "Virgina": "Virginia",
}


# One player's details. The fields are in the same order as in db.save_details, and start as
# unknown.
@dataclass(frozen=True)
class Details:
    date_of_birth: str = NA
    height: str = NA
    weight: str = NA
    position: str = NA
    college: str = NA
    drafted_team: str = NA
    draft_year: str = NA
    draft_round: str = NA
    pick_number: str = NA
    undrafted: bool = True  # until a pick is found
    experience: str = NA
    in_nba: bool = False

    def values(self):
        return astuple(self)


# Turn the roster's date into the usual year-month-day.
def birth_date(text):
    """'JUN 08, 1999' -> '1999-06-08'"""
    return datetime.strptime(text.title(), "%b %d, %Y").date().isoformat() if text else NA


# Decide whether the last school on the roster is a college.
def college(school, pick, known):
    """The player's college, or NA for a club or a high school.

    school: from the roster, or blank. pick: the player's draft row, or None.
    known: every college in the draft files.
    """
    # An undrafted player's school is taken as a college unless it is in CLUBS.
    from_college = pick is None or pick["organization_type"] == COLLEGE
    if not school:
        # On no roster, so the draft file is all there is.
        school = pick["organization"] if pick and from_college else ""
    # Clubs and high schools are NA. A known college counts even if the player was drafted from a
    # club.
    if not school or school in CLUBS or not (from_college or school in known):
        return NA
    return COLLEGES.get(school, school)


# Put each player's details together from the roster and draft rows.
def combine(player_ids, rosters, drafts, in_nba=()):
    """Return player ID -> Details.

    rosters, drafts: rows, oldest season first. in_nba: IDs of everyone in the league this season.
    """
    # Later rows replace earlier ones, which leaves each player's latest roster.
    latest = {row["player_id"]: row for row in rosters}
    picks = {row["person_id"]: row for row in drafts}
    known = {row["organization"] for row in drafts if row["organization_type"] == COLLEGE}
    found = {}
    for player_id in player_ids:
        # Look up the player's latest roster and draft pick. Either can be missing.
        row, pick = latest.get(player_id), picks.get(player_id)
        details = Details(college=college(row["school"] if row else "", pick, known),
                          in_nba=player_id in in_nba)
        # From the roster: birth date, size, position and experience.
        if row:
            details = replace(
                details, date_of_birth=birth_date(row["birth_date"]), height=row["height"] or NA,
                weight=row["weight"].removesuffix(".0") or NA, position=row["position"] or NA,
                # The rosters write R for a rookie.
                experience={"R": "0", "": NA}.get(row["exp"], row["exp"]))
        # From the draft: the team, year, round and pick. The file's season is the one the player
        # started in, named after the year it ends, so the draft was the year before.
        if pick:
            details = replace(details, drafted_team=pick["team_abbreviation"],
                              draft_year=str(int(pick["season"]) - 1),
                              draft_round=pick["round_number"], pick_number=pick["overall_pick"],
                              undrafted=False)
        found[player_id] = details
    return found


# Download and read one file.
def _rows(session, url):
    """Download one CSV as a list of dicts, with blanks as empty text."""
    response = get_with_retries(session, url)
    if response is None:
        raise FetchError(f"nothing at {url}")
    # Read the CSV and trim the spaces around every value.
    rows = [{key: (value or "").strip() for key, value in row.items()}
            for row in csv.DictReader(io.StringIO(response.content.decode("utf-8")))]
    if not rows:
        raise FetchError(f"no rows in {url}")
    return rows


# Download everything and combine it. This is the function `baseline players` calls.
def fetch_details(player_ids, last_season, session):
    """Download every roster and draft up to last_season. Return player ID -> Details."""
    # Files are named after the year a season ends: 2025-26 is 2026.
    years = range(FIRST_YEAR, int(last_season[:4]) + 2)
    # The team rosters, one list for each year.
    by_year = [_rows(session, ROSTER_URL.format(year=year)) for year in years]
    # Team rosters miss some players on short contracts, who do show up on game rosters.
    this_season = by_year[-1] + _rows(session, GAME_ROSTER_URL.format(year=years[-1]))
    # Every draft since the first on file, because veterans were picked long before 2021.
    drafts = [row for year in years for row in _rows(session, DRAFT_URL.format(year=year))]
    return combine(player_ids, [row for rows in by_year for row in rows], drafts,
                   {row["player_id"] for row in this_season})
