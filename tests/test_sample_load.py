"""Run all five commands in order, as a user would, on made-up reports, and check the result.

The PDFs are drawn here and the other files come from FakeSession, so nothing is downloaded.
"""

import csv
import io
import os
from datetime import date

import pytest
from make_report import make_report

from baseline_sports import schedule
from baseline_sports.cli import main
from baseline_sports.fetch import report_names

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
    """Serves the made-up schedule, rosters and draft. Any other address fails the test."""

    status_code = 200

    def __enter__(self):
        return self

    def __exit__(self, *error):
        pass

    def get(self, url, timeout):
        files = {"nba_schedule_": SCHEDULE, "rosters_": ROSTER, "draft_": DRAFT}
        rows = next((rows for name, rows in files.items() if name in url), None)
        assert rows, f"the test tried to download {url}"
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


@pytest.fixture
def load_sample(conn, tmp_path, monkeypatch):
    """Return a function that loads two days, with this reason for one player on the second."""
    # The test database, never the one in .env.
    monkeypatch.setenv("DATABASE_URL", os.environ["TEST_DATABASE_URL"])
    monkeypatch.setattr("baseline_sports.cli.requests.Session", FakeSession)
    monkeypatch.setattr(schedule, "MIN_GAMES", 1)

    def load(reason):
        draw_report(tmp_path, date(2025, 11, 1), "Injury/Illness - Left Calf; Strain")
        draw_report(tmp_path, date(2025, 11, 3), reason)
        for day in ("2025-11-01", "2025-11-03"):
            assert run("load", "--season", "2025-26", "--from", day, "--to", day,
                       "--pdfs", str(tmp_path)) == 0
        for command in (["games", "--season", "2025-26"], ["ids"], ["players"]):
            assert run(*command) == 0
    return load


@pytest.mark.db
def test_a_good_sample_passes_every_check(conn, load_sample, capsys):
    load_sample("Injury/Illness - Left Calf; Strain")
    assert run("check") == 0
    assert "FAIL" not in capsys.readouterr().out
    assert conn.execute("""SELECT player, reason, injury, type, injury_id FROM injury_report
                           WHERE game_date = '2025-11-03' ORDER BY player""").fetchall() == [
        ("Alex Sample", "Injury", "Left Calf", "Strain", "1-20251101"),
        ("Bo Sample", "Illness", "NA", "Flu-Like Symptoms", "2-20251101"),
        ("Cy Sample", "Rest", "NA", "NA", "NA")]


@pytest.mark.db
def test_a_reason_nobody_has_seen_before_fails_the_check(load_sample, capsys):
    load_sample("Injury/Illness - NA; Something New")
    assert run("check") == 1
    assert "FAIL  every Injury/Illness row is sorted" in capsys.readouterr().out
