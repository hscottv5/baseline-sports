"""Turn a parsed report into injury_report rows."""

from dataclasses import astuple, dataclass
from datetime import date

from .seasons import season_of

NA = "NA"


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
    body_area: str
    severity: str

    def values(self):
        return astuple(self)


def fill(value):
    """Give every kind of missing value one spelling."""
    value = " ".join(value.split())
    return NA if value.upper() in ("", "-", "N/A", "NA") else value


def split_reason(text):
    """'Injury/Illness - Left Calf; Strain' -> ('Injury/Illness', 'Left Calf', 'Strain')"""
    reason, _, detail = " ".join(text.split()).partition(" - ")
    body_area, _, severity = detail.partition(";")
    return fill(reason), fill(body_area), fill(severity)


def first_last(name):
    """'Moore Jr., Wendell' -> 'Wendell Moore Jr.'"""
    last, first = name.rsplit(",", 1)  # the last comma: one name is printed 'Udeh, Jr., Ernest'
    return f"{first.strip()} {last.replace(',', '').strip()}".strip()


def build_rows(report):
    """Return one row per player per game, for games played on the day of the report only."""
    rows = {}
    for item in report.listings:
        if item.game_date != report.report_date:
            continue
        row = Row(season_of(item.game_date), item.game_date, fill(item.game_time), item.matchup,
                  item.team, first_last(item.player), fill(item.status), *split_reason(item.reason))
        key = (row.matchup, row.team, row.player)
        if rows.get(key, row) != row:
            raise ValueError(f"{row.player} is listed twice with different details")
        rows[key] = row
    return list(rows.values())
