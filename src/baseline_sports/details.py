"""Find each player's birth date, size, position, college, draft pick and experience.

Everything is matched on the NBA's player ID, never on the name. Size, position and experience
change, so the latest roster a player was on wins.

Data: SportsDataverse (sportsdataverse.org), CC BY 4.0.
"""

import csv
import io
from dataclasses import astuple, dataclass, replace
from datetime import datetime

from .fetch import FetchError, get_with_retries
from .players import RELEASES
from .transform import NA

ROSTER_URL = RELEASES + "nba_stats_rosters/rosters_{year}.csv"
DRAFT_URL = RELEASES + "nba_stats_draft/draft_{year}.csv"
# The first draft on file is 1996. Nobody in the reports is older, so no pick means undrafted.
FIRST_YEAR = 1997  # files are named after the year a season ends
UNDRAFTED = "Undrafted"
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


@dataclass(frozen=True)
class Details:
    date_of_birth: str = NA
    height: str = NA
    weight: str = NA
    position: str = NA
    college: str = NA
    drafted_team: str = UNDRAFTED
    pick_number: str = NA
    experience: str = NA

    def values(self):
        return astuple(self)


def birth_date(text):
    """'JUN 08, 1999' -> '1999-06-08'"""
    return datetime.strptime(text.title(), "%b %d, %Y").date().isoformat() if text else NA


def college(school, pick, known):
    """The player's college, or NA for a club or a high school.

    school: from the roster, or blank. pick: the player's draft row, or None.
    known: every college in the draft files.
    """
    from_college = pick is None or pick["organization_type"] == COLLEGE
    if not school:
        school = pick["organization"] if pick and from_college else ""
    if not school or school in CLUBS or not (from_college or school in known):
        return NA
    return COLLEGES.get(school, school)


def combine(player_ids, rosters, drafts):
    """Return player ID -> Details. rosters and drafts are rows, oldest season first."""
    latest = {row["player_id"]: row for row in rosters}
    picks = {row["person_id"]: row for row in drafts}
    known = {row["organization"] for row in drafts if row["organization_type"] == COLLEGE}
    found = {}
    for player_id in player_ids:
        row, pick = latest.get(player_id), picks.get(player_id)
        details = Details(college=college(row["school"] if row else "", pick, known))
        if row:
            details = replace(
                details, date_of_birth=birth_date(row["birth_date"]), height=row["height"] or NA,
                weight=row["weight"].removesuffix(".0") or NA, position=row["position"] or NA,
                experience={"R": "0", "": NA}.get(row["exp"], row["exp"]))
        if pick:
            details = replace(details, drafted_team=pick["team_abbreviation"],
                              pick_number=pick["overall_pick"])
        found[player_id] = details
    return found


def _rows(session, url):
    response = get_with_retries(session, url)
    if response is None:
        raise FetchError(f"nothing at {url}")
    rows = [{key: (value or "").strip() for key, value in row.items()}
            for row in csv.DictReader(io.StringIO(response.content.decode("utf-8")))]
    if not rows:
        raise FetchError(f"no rows in {url}")
    return rows


def fetch_details(player_ids, last_season, session):
    years = range(FIRST_YEAR, int(last_season[:4]) + 2)
    rosters = [row for year in years for row in _rows(session, ROSTER_URL.format(year=year))]
    drafts = [row for year in years for row in _rows(session, DRAFT_URL.format(year=year))]
    return combine(player_ids, rosters, drafts)
