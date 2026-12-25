from datetime import date, timedelta

import pytest

from baseline_sports.check import run_checks
from baseline_sports.cli import refresh_ids, show_checks
from baseline_sports.db import load_day, load_games
from baseline_sports.injuries import MAX_GAP, assign, side_and_part
from baseline_sports.players import ALIASES, Directory, name_key
from baseline_sports.schedule import Game
from baseline_sports.transform import Row

START = date(2025, 11, 1)
DAYS = [START + timedelta(days=2 * n) for n in range(40)]  # one team game every other day


def directory(*players):
    found = Directory()
    for player_id, name in players:
        found.add("2025-26", player_id, name)
    return found


@pytest.mark.parametrize(("one", "other"), [
    ("AJ Green", "A.J. Green"),
    ("Jimmy Butler", "Jimmy Butler III"),
    ("Karim Lopez", "Karim López"),
    ("Terrence Shannon Jr", "Terrence Shannon Jr."),
])
def test_two_spellings_are_one_player(one, other):
    assert name_key(one) == name_key(other)


def test_find_player():
    known = directory(("1", "Alex Sample"), ("2", "Bo Twin"), ("3", "Bo Twin"))
    assert known.find("Alex Sample Jr.", "2025-26") == "1"
    assert known.find("Bo Twin", "2025-26") is None  # two players fit, so do not guess
    assert known.find("Nobody Here", "2025-26") is None
    assert known.find("Alexandre Sarr", "2025-26") == ALIASES["Alexandre Sarr"]


def test_shared_name_is_settled_by_season():
    known = directory(("1", "Bo Twin"))
    known.add("2021-22", "2", "Bo Twin")
    assert [known.find("Bo Twin", s) for s in ("2021-22", "2025-26", "2023-24")] == ["2", "1", None]


@pytest.mark.parametrize(("text", "expected"), [
    (("Injury", "ACL", "Surgery", "Left"), ("Left", "Knee")),
    (("Injury", "Great Toe", "Sprain", "Right"), ("Right", "Toe")),
    (("Injury", "Lower Back", "Spasms", "NA"), ("", "Back")),
    (("Injury", "Knee, Right Ankle", "Sprain", "Left"), ("Left", "Knee")),
    (("Injury", "Achilles Tendon", "Repair", "Right"), ("Right", "Achilles")),
    (("Illness", "NA", "Non-Covid Illness", "NA"), ("", "Illness")),
    (("Injury", "NA", "Surgical Recovery", "NA"), ("", "Unspecified")),
    # A side that has no use, and one that is only next to the part.
    (("Injury", "Rib", "Contusion", "Left"), ("", "Torso")),
    (("Injury", "General", "Right Knee Soreness", "NA"), ("Right", "Knee")),
    (("Injury/Illness", "NA", "Family Reasons", "NA"), ("", "Unspecified")),
    (("Concussion Protocol", "NA", "NA", "NA"), ("", "Head")),
    (("Rest", "Knee", "Injury Management", "Left"), None),
    (("G League", "Two-Way", "NA", "NA"), None),
])
def test_side_and_part(text, expected):
    assert side_and_part(*text) == expected


def row(game, area="Knee", reason="Injury", side="Left"):
    return (DAYS[game], "BOS", reason, area, "Sprain", side)


def ids(*rows):
    injuries, found = assign("7", list(rows), {"BOS": DAYS})
    return [injury.values() for injury in injuries], [pair[0] for pair in found]


def test_one_injury_keeps_its_id_when_the_wording_changes():
    injuries, found = ids(row(0), row(1, "ACL"), row(2, side="NA"))
    assert found == ["7-20251101"] * 3
    assert injuries == [("7-20251101", "7", "Left Knee", DAYS[0], DAYS[2], 3)]


def test_the_gap_limit():
    first, last = 0, MAX_GAP + 1  # unlisted for exactly MAX_GAP team games
    assert len(set(ids(row(first), row(last))[1])) == 1
    assert len(set(ids(row(first), row(last + 1))[1])) == 2


def test_an_illness_in_the_middle_does_not_split_an_injury():
    found = ids(row(0), row(1, "Illness", side="NA"), row(2))[1]
    assert found[0] == found[2] != found[1]


def test_other_side_and_other_reasons():
    found = ids(row(0), row(1, side="Right"), row(2, "NA", "Rest", "NA"))[1]
    assert found == ["7-20251101", "7-20251103", "NA"]


def test_occurrence_id_starts_again_each_season_but_the_injury_does_not():
    days = [date(2025, 4, 10), date(2025, 4, 13), date(2025, 10, 21), date(2025, 10, 23)]
    rows = [(day, "BOS", "Injury", "Knee", "Surgery", "Left") for day in days]
    _, found = assign("7", rows, {"BOS": days})
    assert {pair[0] for pair in found} == {"7-20250410"}
    assert [pair[1] for pair in found] == ["2025-04-10"] * 2 + ["2025-10-21"] * 2


@pytest.fixture
def loaded(conn):
    load_games(conn, "2025-26", [
        Game("2025-26", day, "BOS@NYK", "Regular Season", "NA", "Final", True) for day in DAYS[:3]])
    for day, player in zip(DAYS[:3], ["A.J. Green", "AJ Green", "Alex Sample"], strict=True):
        rows = [Row("2025-26", day, "07:00 (ET)", "BOS@NYK", "BOS", player, "Out",
                    "Injury", "Knee", "Sprain", "Left")]
        load_day(conn, day, "url", "hash", rows, [])
    return conn


def failed(conn):
    fill_details(conn)
    return [name for name, problems in run_checks(conn) if problems]


def fill_details(conn):
    """Stand in for `baseline players`, which has its own tests."""
    conn.execute("UPDATE player SET undrafted = true")


@pytest.mark.db
def test_ids_are_stored_and_can_be_worked_out_again(loaded, monkeypatch):
    known = directory(("1", "AJ Green"), ("2", "Alex Sample"))
    monkeypatch.setattr("baseline_sports.cli.fetch_players", lambda seasons, session: known)
    for _ in range(2):
        assert refresh_ids(loaded, None, out=lambda _: None)
        assert loaded.execute("""SELECT player_id, injury_id, occurrence_id
                                 FROM injury_report ORDER BY game_date""").fetchall() == [
            ("1", "1-20251101", "2025-11-01"), ("1", "1-20251101", "2025-11-01"),
            ("2", "2-20251105", "2025-11-05")]
    fill_details(loaded)
    assert show_checks(loaded, out=lambda _: None)


@pytest.mark.db
def test_an_unknown_player_is_named_and_fails_the_check(loaded, monkeypatch):
    known = directory(("1", "AJ Green"))
    monkeypatch.setattr("baseline_sports.cli.fetch_players", lambda seasons, session: known)
    lines = []
    assert not refresh_ids(loaded, None, out=lines.append)
    assert "Alex Sample" in lines[-1]
    assert failed(loaded) == ["every row has a player ID"]


@pytest.mark.db
@pytest.mark.parametrize(("damage", "check"), [
    ("DELETE FROM injury_report WHERE player = 'Alex Sample'", "as many rows"),
    ("DELETE FROM game WHERE game_date = '2025-11-01'", "on the schedule"),
    ("UPDATE injury_report SET type = ' Sprain'", "spaces"),
    ("UPDATE injury_report SET injury = 'Left Knee Surgery'", "injury column"),
    ("UPDATE injury_report SET injury = 'Left Knee'", "no side"),
    ("UPDATE injury_report SET team = 'LAL'", "two playing"),
    ("UPDATE injury_report SET occurrence_id = '2025-11-03'", "first date that season"),
    ("UPDATE injury_report SET injury_id = 'NA'", "has an injury ID"),
    ("INSERT INTO injury_report SELECT season, game_date, game_time, 'LAL@NYK', 'LAL', player, "
     "status, reason, injury, type, player_id FROM injury_report LIMIT 1", "two teams"),
    ("UPDATE injury SET games_listed = 9", "agrees with the rows"),
    ("DELETE FROM source_report WHERE report_date = '2025-11-03'", "has a report"),
])
def test_each_check_catches_its_problem(loaded, monkeypatch, damage, check):
    known = directory(("1", "AJ Green"), ("2", "Alex Sample"))
    monkeypatch.setattr("baseline_sports.cli.fetch_players", lambda seasons, session: known)
    refresh_ids(loaded, None, out=lambda _: None)
    assert failed(loaded) == []
    loaded.execute(damage)
    assert any(check in name for name in failed(loaded))
