"""Read the table in an injury report PDF.

A long reason wraps onto lines above and below the player's name, so reading the text line by
line can attach half a reason to the wrong player. The table's ruled lines mark where each row
starts and ends, so rows are cut on those instead.

Used by `baseline load`. The way through is parse_report, which calls _table_rows for the rows of
each page, which calls _lines and _text to turn positioned words into text.
"""

import re
from dataclasses import dataclass, field, replace
from datetime import date, datetime

import pdfplumber

# Team names as the reports print them, and the three-letter codes stored in the database.
TEAMS = {
    "Atlanta Hawks": "ATL", "Boston Celtics": "BOS", "Brooklyn Nets": "BKN",
    "Charlotte Hornets": "CHA", "Chicago Bulls": "CHI", "Cleveland Cavaliers": "CLE",
    "Dallas Mavericks": "DAL", "Denver Nuggets": "DEN", "Detroit Pistons": "DET",
    "Golden State Warriors": "GSW", "Houston Rockets": "HOU", "Indiana Pacers": "IND",
    "LA Clippers": "LAC", "Los Angeles Clippers": "LAC", "Los Angeles Lakers": "LAL",
    "Memphis Grizzlies": "MEM", "Miami Heat": "MIA", "Milwaukee Bucks": "MIL",
    "Minnesota Timberwolves": "MIN", "New Orleans Pelicans": "NOP", "New York Knicks": "NYK",
    "Oklahoma City Thunder": "OKC", "Orlando Magic": "ORL", "Philadelphia 76ers": "PHI",
    "Phoenix Suns": "PHX", "Portland Trail Blazers": "POR", "Sacramento Kings": "SAC",
    "San Antonio Spurs": "SAS", "Toronto Raptors": "TOR", "Utah Jazz": "UTA",
    "Washington Wizards": "WAS",
}
# The only values each part of the table can hold. Anything else means it was misread.
STATUSES = {"Out", "Doubtful", "Questionable", "Probable", "Available"}
COLUMNS = ["date", "time", "matchup", "team", "player", "status", "reason"]
NOT_SUBMITTED = "NOT YET SUBMITTED"
ALL_STAR_TEAM = "Non-NBA Team"  # the All-Star game is printed as UNK@UNK


# The error for a PDF that cannot be trusted.
class ParseError(ValueError):
    """The report does not look as expected, so none of it should be trusted."""


# One player's line in the report, as printed. transform.py cleans it up.
@dataclass(frozen=True)
class Listing:
    game_date: date
    game_time: str
    matchup: str
    team: str
    player: str  # "Last, First", as printed
    status: str  # blank if the report left it out
    reason: str


# Everything read from one PDF.
@dataclass
class ParsedReport:
    report_date: date
    listings: list = field(default_factory=list)
    not_submitted: list = field(default_factory=list)  # (game date, matchup, team)


# Step 1: turn loose words into lines. A PDF stores each word with its position, not in sentences.
def _lines(words):
    """Group words that share a baseline, top to bottom."""
    lines = []
    for word in sorted(words, key=lambda w: (w["top"], w["x0"])):
        # Less than 2 points apart in height is the same line. Otherwise a new line starts.
        if lines and abs(word["top"] - lines[-1][0]["top"]) < 2:
            lines[-1].append(word)
        else:
            lines.append([word])
    return [sorted(line, key=lambda w: w["x0"]) for line in lines]


# Step 2: turn the words of one cell into text.
def _text(words):
    """Join the words of one table cell, which may run over several lines."""
    text = ""
    for line in _lines(words):
        # A line that breaks inside a hyphenated word ('Non-' / 'displaced') joins without a space.
        gap = "" if re.search(r"\w-$", text) else " "
        text += gap + " ".join(word["text"] for word in line)
    return text.strip()


# Step 3: cut each page into table rows and columns.
def _table_rows(pdf):
    """Yield (page number, {column: text}) for each ruled row, and check the title on every page."""
    # Where each column starts, learned from the header. Later pages may not repeat the header.
    left_edges = None
    # Go page by page. First sort the page's lines into title, header and table text.
    for number, page in enumerate(pdf.pages, start=1):
        body = []
        for line in _lines(page.extract_words(x_tolerance=1.2, y_tolerance=2)):
            text = " ".join(word["text"] for word in line)
            if text.startswith("Injury Report:"):
                yield number, text
            elif text.startswith("Game Date Game Time"):
                # Each column starts at the first word of its name: "Game", not "Date".
                second_words = ("Date", "Time", "Name", "Status")
                names = [w["x0"] for w in line if w["text"] not in second_words]
                if len(names) != len(COLUMNS):
                    raise ParseError(f"page {number}: unexpected header {text!r}")
                # A little to the left, because cell text does not line up exactly with the header.
                left_edges = [x - 3 for x in names]
            # Everything else is table text, except the page number.
            elif not re.fullmatch(r"Page \d+ of \d+", text):
                body.extend(line)
        # A page with no table text has nothing to read. Table text with no header cannot be read.
        if not body:
            continue
        if left_edges is None:
            raise ParseError(f"page {number}: no table header found")

        player_left, status_left = left_edges[4], left_edges[5]
        # The ruled lines that cross the player column are the ones between players.
        rules = sorted({
            line["top"] for line in page.lines
            if line["x0"] < player_left + 10 and line["x1"] > status_left - 10
        })
        # Put every word into its row and column.
        rows = {}
        for word in body:
            # The number of ruled lines above a word gives its row, and the number of column edges
            # to its left gives its column.
            middle = (word["top"] + word["bottom"]) / 2
            row = rows.setdefault(sum(rule < middle for rule in rules), {c: [] for c in COLUMNS})
            column = max(sum(edge <= word["x0"] for edge in left_edges) - 1, 0)
            row[COLUMNS[column]].append(word)
        # Hand the finished rows to parse_report, top to bottom.
        for index in sorted(rows):
            yield number, {column: _text(words) for column, words in rows[index].items()}


# Step 4: turn the rows into listings. This is the function `baseline load` calls.
def parse_report(path):
    """Read one PDF into a ParsedReport. Raise ParseError at the first thing that looks wrong."""
    report = None
    # The report prints the date, time, matchup and team once and leaves them blank on the rows
    # below, so the last value seen is remembered and carried down.
    game_date = game_time = matchup = team = None
    last_page = None
    with pdfplumber.open(path) as pdf:
        for page, row in _table_rows(pdf):
            where = f"page {page}: {row}"
            # The title line, which carries the date of the report.
            if isinstance(row, str):
                found = re.match(r"Injury Report: (\d\d/\d\d/\d\d) ", row)
                if not found:
                    raise ParseError(where)
                report = report or ParsedReport(
                    datetime.strptime(found.group(1), "%m/%d/%y").date())
                continue
            if report is None:
                raise ParseError("no report date found")
            # Remember whether this is the first row of a page, for a reason that runs over a page
            # break.
            first_on_page, last_page = page != last_page, page
            # A new date, matchup or team clears what was remembered under the old one.
            if row["date"]:
                game_date = datetime.strptime(row["date"], "%m/%d/%Y").date()
                game_time = matchup = team = None
            # The game time, without the "(ET)" that follows it.
            if row["time"]:
                game_time = row["time"].removesuffix("(ET)").strip()
            # The matchup, which must look like DET@WAS.
            if row["matchup"]:
                if not re.fullmatch(r"[A-Z]{3}@[A-Z]{3}", row["matchup"]):
                    raise ParseError(where)
                matchup, team = row["matchup"], None
            # The team, turned into its three-letter code.
            if row["team"] == ALL_STAR_TEAM:
                team = ALL_STAR_TEAM
            elif row["team"]:
                # An unknown team, or one that is not in this matchup: the table was misread.
                team = TEAMS.get(row["team"])
                if team is None or matchup is None or team not in matchup.split("@"):
                    raise ParseError(where)
            # Nothing about a player on this row.
            if not (row["player"] or row["status"] or row["reason"]):
                continue
            # A player needs a date, a matchup and a team. All-Star players are left out.
            if game_date is None or matchup is None or team is None:
                raise ParseError(where)
            if team == ALL_STAR_TEAM:
                continue

            # The team had not filed. Kept apart, so it is not mistaken for a healthy team.
            if row["reason"] == NOT_SUBMITTED and not row["player"]:
                report.not_submitted.append((game_date, matchup, team))
            elif row["player"]:
                # Names are "Last, First". Anything else means the columns were cut wrong.
                if "," not in row["player"] or (row["status"] and row["status"] not in STATUSES):
                    raise ParseError(where)
                # A normal player line: save it.
                report.listings.append(
                    Listing(game_date, game_time or "", matchup, team, row["player"],
                            row["status"], row["reason"]))
            elif first_on_page and page > 1 and report.listings and not row["status"]:
                # The last reason on the previous page carries on at the top of this one.
                last = report.listings[-1]
                report.listings[-1] = replace(last, reason=f"{last.reason} {row['reason']}")
            else:
                raise ParseError(where)
    if report is None:
        raise ParseError("empty report")
    return report
