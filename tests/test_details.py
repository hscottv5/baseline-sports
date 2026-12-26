import csv
import io

import psycopg
import pytest

from baseline_sports.check import run_checks
from baseline_sports.cli import refresh_players
from baseline_sports.db import load_day, migrate
from baseline_sports.details import Details, birth_date, college, combine, fetch_details
from baseline_sports.fetch import FetchError
from baseline_sports.transform import Row

ROSTER = {"player_id": "1", "birth_date": "JUN 08, 1999", "height": "6-3", "weight": "200.0",
          "position": "G", "school": "Sample State", "exp": "R"}
PICK = {"person_id": "1", "season": "2004", "round_number": "1", "overall_pick": "24",
        "team_abbreviation": "SEA", "organization": "Sample State",
        "organization_type": "College/University"}
CLUB = {**PICK, "organization": "Test Club", "organization_type": "Other Team/Club"}


def test_a_drafted_player():
    assert combine(["1"], [ROSTER], [PICK])["1"] == Details(
        "1999-06-08", "6-3", "200", "G", "Sample State", "SEA", "2003", "1", "24", False, "0")


def test_the_latest_roster_wins():
    later = {**ROSTER, "weight": "210", "position": "G-F", "exp": "4"}
    found = combine(["1"], [ROSTER, later], [])["1"]
    assert (found.weight, found.position, found.experience) == ("210", "G-F", "4")


def test_a_player_on_no_roster_keeps_the_draft_facts():
    found = combine(["1", "2"], [], [PICK])
    assert found["1"] == Details(
        college="Sample State", drafted_team="SEA", draft_year="2003", draft_round="1",
        pick_number="24", undrafted=False)
    assert found["2"] == Details()
    assert found["2"].undrafted


def test_in_nba_is_only_for_this_season():
    found = combine(["1", "2"], [ROSTER], [PICK], in_nba={"2"})
    assert (found["1"].in_nba, found["2"].in_nba) == (False, True)


def test_a_missing_value_is_na():
    blank = {**ROSTER, "birth_date": "", "height": "", "weight": "", "position": "", "school": "",
             "exp": ""}
    assert combine(["1"], [blank], [])["1"] == Details()


@pytest.mark.parametrize(("school", "pick", "expected"), [
    ("Sample State", None, "Sample State"),
    ("Real Madrid", None, "NA"),
    ("", PICK, "Sample State"),
    ("", CLUB, "NA"),
    ("Some HS (TX)", CLUB, "NA"),
    ("Sample State", CLUB, "Sample State"),  # left college, then drafted from a club
    ("UCONN", None, "Connecticut"),
])
def test_college(school, pick, expected):
    assert college(school, pick, {"Sample State"}) == expected


def test_a_birth_date_in_a_new_format_is_an_error():
    with pytest.raises(ValueError):
        birth_date("1999/06/08")


class FakeSession:
    """Serves one roster and one draft, the same for every year."""

    def __init__(self, status=200):
        self.status_code = status

    def get(self, url, timeout):
        row = ROSTER if "roster" in url else PICK
        out = io.StringIO()
        writer = csv.DictWriter(out, row)
        writer.writeheader()
        writer.writerow(row)
        self.content = out.getvalue().encode()
        return self


def test_a_missing_file_stops_the_run():
    with pytest.raises(FetchError):
        fetch_details(["1"], "2025-26", FakeSession(404))


@pytest.mark.db
def test_details_are_stored_and_checked(conn):
    day = birth_date("NOV 01, 2025")
    load_day(conn, day, "url", "hash", [Row("2025-26", day, "07:00 (ET)", "BOS@NYK", "BOS",
             "Alex Sample", "Out", "Rest", "NA", "NA", "NA")], [])
    conn.execute("INSERT INTO player (player_id, player) VALUES ('1', 'Alex Sample')")

    def details_ok():
        return next(not found for name, found in run_checks(conn) if "details" in name)

    assert not details_ok()
    refresh_players(conn, FakeSession(), out=lambda _: None)
    assert conn.execute("SELECT * FROM player").fetchone() == (
        "1", "Alex Sample", "1999-06-08", "6-3", "200", "G", "Sample State", "SEA", "24", "0",
        True, "2003", "1", False)
    assert details_ok()
    with pytest.raises(psycopg.errors.CheckViolation):
        conn.execute("UPDATE player SET height = 'tall'")


@pytest.mark.db
def test_no_players_yet(conn):
    with pytest.raises(ValueError, match="baseline ids"):
        refresh_players(conn, FakeSession())


@pytest.mark.db
def test_undrafted_moves_out_of_the_team_column(conn):
    conn.execute("INSERT INTO player (player_id, player, drafted_team) VALUES "
                 "('1', 'Alex Sample', 'Undrafted'), ('2', 'Bo Sample', 'SEA')")
    migrate(conn)
    assert conn.execute(
        "SELECT player_id, drafted_team, undrafted FROM player ORDER BY 1").fetchall() == [
        ("1", "NA", True), ("2", "SEA", False)]
