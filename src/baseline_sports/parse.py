"""Read the table in an injury report PDF.

A long reason wraps onto lines above and below the player's name, so reading the text line by
line can attach half a reason to the wrong player. The table's ruled lines mark where each row
starts and ends, so rows are cut on those instead.
"""

import re
from dataclasses import dataclass, field, replace
from datetime import date, datetime

import pdfplumber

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
STATUSES = {"Out", "Doubtful", "Questionable", "Probable", "Available"}
COLUMNS = ["date", "time", "matchup", "team", "player", "status", "reason"]
NOT_SUBMITTED = "NOT YET SUBMITTED"
ALL_STAR_TEAM = "Non-NBA Team"  # the All-Star game is printed as UNK@UNK


class ParseError(ValueError):
    """The report does not look as expected, so none of it should be trusted."""


@dataclass(frozen=True)
class Listing:
    game_date: date
    game_time: str
    matchup: str
    team: str
    player: str  # "Last, First", as printed
    status: str  # blank if the report left it out
    reason: str


@dataclass
class ParsedReport:
    report_date: date
    listings: list = field(default_factory=list)
    not_submitted: list = field(default_factory=list)  # (game date, matchup, team)


def _lines(words):
    """Group words that share a baseline, top to bottom."""
    lines = []
    for word in sorted(words, key=lambda w: (w["top"], w["x0"])):
        if lines and abs(word["top"] - lines[-1][0]["top"]) < 2:
            lines[-1].append(word)
        else:
            lines.append([word])
    return [sorted(line, key=lambda w: w["x0"]) for line in lines]


def _text(words):
    text = ""
    for line in _lines(words):
        # A line that breaks inside a hyphenated word ('Non-' / 'displaced') joins without a space.
        gap = "" if re.search(r"\w-$", text) else " "
        text += gap + " ".join(word["text"] for word in line)
    return text.strip()


def _table_rows(pdf):
    """Yield (page number, {column: text}) for each ruled row, and check the title on every page."""
    left_edges = None
    for number, page in enumerate(pdf.pages, start=1):
        body = []
        for line in _lines(page.extract_words(x_tolerance=1.2, y_tolerance=2)):
            text = " ".join(word["text"] for word in line)
            if text.startswith("Injury Report:"):
                yield number, text
            elif text.startswith("Game Date Game Time"):
                second_words = ("Date", "Time", "Name", "Status")
                names = [w["x0"] for w in line if w["text"] not in second_words]
                if len(names) != len(COLUMNS):
                    raise ParseError(f"page {number}: unexpected header {text!r}")
                left_edges = [x - 3 for x in names]
            elif not re.fullmatch(r"Page \d+ of \d+", text):
                body.extend(line)
        if not body:
            continue
        if left_edges is None:
            raise ParseError(f"page {number}: no table header found")

        player_left, status_left = left_edges[4], left_edges[5]
        rules = sorted({
            line["top"] for line in page.lines
            if line["x0"] < player_left + 10 and line["x1"] > status_left - 10
        })
        rows = {}
        for word in body:
            middle = (word["top"] + word["bottom"]) / 2
            row = rows.setdefault(sum(rule < middle for rule in rules), {c: [] for c in COLUMNS})
            column = max(sum(edge <= word["x0"] for edge in left_edges) - 1, 0)
            row[COLUMNS[column]].append(word)
        for index in sorted(rows):
            yield number, {column: _text(words) for column, words in rows[index].items()}


def parse_report(path):
    report = None
    game_date = game_time = matchup = team = None
    last_page = None
    with pdfplumber.open(path) as pdf:
        for page, row in _table_rows(pdf):
            where = f"page {page}: {row}"
            if isinstance(row, str):
                found = re.match(r"Injury Report: (\d\d/\d\d/\d\d) ", row)
                if not found:
                    raise ParseError(where)
                report = report or ParsedReport(
                    datetime.strptime(found.group(1), "%m/%d/%y").date())
                continue
            if report is None:
                raise ParseError("no report date found")
            first_on_page, last_page = page != last_page, page
            if row["date"]:
                game_date = datetime.strptime(row["date"], "%m/%d/%Y").date()
                game_time = matchup = team = None
            if row["time"]:
                game_time = row["time"].removesuffix("(ET)").strip()
            if row["matchup"]:
                if not re.fullmatch(r"[A-Z]{3}@[A-Z]{3}", row["matchup"]):
                    raise ParseError(where)
                matchup, team = row["matchup"], None
            if row["team"] == ALL_STAR_TEAM:
                team = ALL_STAR_TEAM
            elif row["team"]:
                team = TEAMS.get(row["team"])
                if team is None or matchup is None or team not in matchup.split("@"):
                    raise ParseError(where)
            if not (row["player"] or row["status"] or row["reason"]):
                continue
            if game_date is None or matchup is None or team is None:
                raise ParseError(where)
            if team == ALL_STAR_TEAM:
                continue

            if row["reason"] == NOT_SUBMITTED and not row["player"]:
                report.not_submitted.append((game_date, matchup, team))
            elif row["player"]:
                if "," not in row["player"] or (row["status"] and row["status"] not in STATUSES):
                    raise ParseError(where)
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
