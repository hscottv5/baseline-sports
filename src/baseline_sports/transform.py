"""Turn a parsed report into injury_report rows.

Used by `baseline load`, between reading the PDF and saving the rows.
"""

from dataclasses import astuple, dataclass
from datetime import date

from .classify import UNSORTED, classify
from .seasons import season_of
from .terms import sort_terms, split_side

# How every missing value is written, in every table.
NA = "NA"
# The ways the reports spell a missing value.
MISSING = {"", "-", "N/A", "N//A", "NA", "NOT AVAILABLE"}


# One finished row of injury_report. The fields are in the same order as the table's columns.
@dataclass(frozen=True)
class Row:
    season: str
    game_date: date
    game_time: str
    matchup: str
    team: str
    player: str
    status: str
    reason: str
    injury: str
    type: str
    side: str

    def values(self):
        """The columns in table order, for the INSERT in db.load_day."""
        return astuple(self)


# Turn blanks, dashes, empty quotes and N/A into NA, and remove extra spaces.
def fill(value):
    """Give every kind of missing value one spelling."""
    value = " ".join(value.split())
    return NA if value.strip(' "“”').upper() in MISSING else value


# Split the report's one reason column into reason, injury, type and side.
def split_reason(text):
    """'Injury/Illness - Left Calf; Strain' -> ('Injury', 'Calf', 'Strain', 'Left')"""
    # The reason comes before " - ". The injury and the type after it are split by ";".
    reason, _, detail = " ".join(text.split()).partition(" - ")
    injury, _, type_ = detail.partition(";")
    # Words such as Surgery or Sprain belong in type, wherever the report printed them.
    injury, type_ = sort_terms(injury.strip(), type_.strip())
    injury, side = split_side("" if fill(injury) == NA else injury, type_)
    reason, injury, type_, side = fill(reason), fill(injury), fill(type_), fill(side)
    # The reports use one reason for both. The keywords in the text say which one it is.
    if reason == UNSORTED:
        reason = classify(injury, type_)
    return reason, injury, type_, side


# Turn "Last, First" into "First Last".
def first_last(name):
    """'Moore Jr., Wendell' -> 'Wendell Moore Jr.'"""
    last, first = name.rsplit(",", 1)  # the last comma: one name is printed 'Udeh, Jr., Ernest'
    return f"{first.strip()} {last.replace(',', '').strip()}".strip()


# Turn a whole report into rows. This is the function `baseline load` calls.
def build_rows(report):
    """Return one row per player per game, for games played on the day of the report only."""
    rows = {}
    for item in report.listings:
        # A report also lists tomorrow's games. Those rows come from tomorrow's own report.
        if item.game_date != report.report_date:
            continue
        # Build the row, cleaning each value on the way.
        row = Row(season_of(item.game_date), item.game_date, fill(item.game_time), item.matchup,
                  item.team, first_last(item.player), fill(item.status), *split_reason(item.reason))
        key = (row.matchup, row.team, row.player)
        # The same row twice is harmless. Two different rows for one player are not.
        if rows.get(key, row) != row:
            raise ValueError(f"{row.player} is listed twice with different details")
        # Keep one row per player per game.
        rows[key] = row
    return list(rows.values())
