"""Made-up reports, schedule, rosters and draft, loaded with the real `baseline` commands.

test_sample_load.py uses it, and CI runs it to fill a database for dbt:

    DATABASE_URL=postgresql://.../baseline_dbt_test python tests/sample.py

The PDFs are drawn here and the other files come from FakeSession, so nothing is downloaded.
"""

import csv
import io
import os
import sys
import tempfile
from datetime import date
from pathlib import Path
from unittest.mock import patch

import psycopg
from make_report import make_report

from baseline_sports import schedule
from baseline_sports.cli import main
from baseline_sports.fetch import report_names

STRAIN = "Injury/Illness - Left Calf; Strain"
SCHEDULE = [
    {"game_date": day, "away_abbreviation": "DET", "home_abbreviation": "WSH", "season_type": "2",
     "notes_headline": "", "status_type_description": "Final"}
    for day in ("2025-11-01", "2025-11-03")]
ROSTER = [
    {"player_id": number, "player": name, "birth_date": "JUN 08, 1999", "height": "6-3",
     "weight": "200", "position": "G", "school": "Sample State", "exp": "4"}
    for number, name in (("1", "Alex Sample"), ("2", "Bo Sample"), ("3", "Cy Sample"))]
DRAFT = [
    {"person_id": "1", "season": "2022", "round_number": "1", "overall_pick": "24",
     "team_abbreviation": "SEA", "organization": "Sample State",
     "organization_type": "College/University"}]


class FakeSession:
    """Serves the made-up schedule, rosters and draft. Any other address is an error."""

    status_code = 200

    def __enter__(self):
        return self

    def __exit__(self, *error):
        pass

    def get(self, url, timeout):
        files = {"nba_schedule_": SCHEDULE, "rosters_": ROSTER, "draft_": DRAFT}
        rows = next((rows for name, rows in files.items() if name in url), None)
        assert rows, f"the sample tried to download {url}"
        out = io.StringIO()
        writer = csv.DictWriter(out, rows[0])
        writer.writeheader()
        writer.writerows(rows)
        self.content = out.getvalue().encode()
        return self


def draw_report(folder, day, reason):
    shown = f"{day:%m/%d/%Y}"
    make_report(folder / report_names(day)[0], [[
        [shown, "07:00 (ET)", "DET@WAS", "Detroit Pistons", "Sample, Alex", "Out", reason],
        ["", "", "", "", "Sample, Bo", "Questionable", "Injury/Illness - NA; Flu-Like Symptoms"],
        ["", "", "", "Washington Wizards", "Sample, Cy", "Out", "Rest"],
    ]], title_date=f"{day:%m/%d/%y}")


def run(*command):
    """Run one command and return its exit code."""
    try:
        main(command)
    except SystemExit as stop:
        return stop.code
    return 0


def load_sample(folder, reason=STRAIN):
    """Load two days into DATABASE_URL, with this reason for one player on the second."""
    draw_report(folder, date(2025, 11, 1), STRAIN)
    draw_report(folder, date(2025, 11, 3), reason)
    with (patch("baseline_sports.cli.requests.Session", FakeSession),
          patch.object(schedule, "MIN_GAMES", 1)):
        for day in ("2025-11-01", "2025-11-03"):
            assert run("load", "--season", "2025-26", "--from", day, "--to", day,
                       "--pdfs", str(folder)) == 0
        for command in (["games", "--season", "2025-26"], ["ids"], ["players"]):
            assert run(*command) == 0


if __name__ == "__main__":
    # Made-up rows must never land among real ones.
    name = psycopg.conninfo.conninfo_to_dict(os.environ.get("DATABASE_URL", "")).get("dbname", "")
    if not name.endswith("_test"):
        sys.exit("DATABASE_URL must name a database ending in _test")
    with tempfile.TemporaryDirectory() as temp:
        load_sample(Path(temp))
