from datetime import date

import psycopg
import pytest
from make_report import make_report

from baseline_sports.cli import days_to_load, load
from baseline_sports.db import load_day, loaded_days, migrate
from baseline_sports.fetch import report_names
from baseline_sports.seasons import SEASONS, phase_dates
from baseline_sports.transform import Row

DAY = date(2026, 12, 20)
REPORT = [
    ["12/20/2026", "07:00 (ET)", "DET@WAS", "Detroit Pistons", "Guard, Test", "Out",
     "Injury/Illness - Left Calf; Strain"],
    ["", "", "", "Washington Wizards", "", "", "NOT YET SUBMITTED"],
    ["12/21/2026", "07:00 (ET)", "MIA@CHA", "Miami Heat", "Wing, Test", "Out", "Rest"],
]


def rows_in(conn, table="injury_report"):
    return conn.execute(f"SELECT * FROM {table}").fetchall()


@pytest.mark.db
def test_pdf_to_postgres(conn, tmp_path):
    make_report(tmp_path / report_names(DAY)[0], [REPORT])
    assert load(conn, [DAY], tmp_path, session=None, out=lambda _: None) == []
    assert rows_in(conn) == [("2026-27", DAY, "07:00", "DET@WAS", "DET", "Test Guard", "Out",
                              "Injury", "Left Calf", "Strain", "NA", "NA", "NA")]
    assert rows_in(conn, "team_not_submitted") == [(DAY, "DET@WAS", "WAS")]


@pytest.mark.db
def test_loading_a_day_twice_changes_nothing(conn, tmp_path):
    make_report(tmp_path / report_names(DAY)[0], [REPORT])
    for _ in range(2):
        load(conn, [DAY], tmp_path, session=None, out=lambda _: None)
    assert len(rows_in(conn)) == 1
    assert loaded_days(conn) == {DAY}


@pytest.mark.db
def test_bad_day_is_reported_and_the_rest_still_load(conn, tmp_path):
    bad = date(2026, 12, 19)
    make_report(tmp_path / report_names(bad)[0], [REPORT])  # says 20 December inside
    make_report(tmp_path / report_names(DAY)[0], [REPORT])
    messages = []
    assert load(conn, [bad, DAY], tmp_path, session=None, out=messages.append) == [bad]
    assert "FAILED" in messages[0]
    assert loaded_days(conn) == {DAY}


@pytest.mark.db
def test_failed_reload_keeps_the_old_rows(conn):
    good = Row("2026-27", DAY, "07:00", "DET@WAS", "DET", "Test Guard", "Out", "Rest", "NA", "NA")
    blank = Row("2026-27", DAY, "07:00", "DET@WAS", "DET", "Test Wing", "Out", "", "NA", "NA")
    load_day(conn, DAY, "url", "sha", [good], [])
    with pytest.raises(psycopg.errors.CheckViolation):
        load_day(conn, DAY, "url", "sha", [good, blank], [])
    assert rows_in(conn) == [(*good.values(), "NA", "NA", "NA")]


def test_today_is_left_until_its_last_report_is_out():
    assert days_to_load(date(2026, 12, 19), date(2027, 4, 11), today=date(2026, 12, 21)) == [
        date(2026, 12, 19), date(2026, 12, 20)]


def test_season_dates_are_in_order():
    for season, dates in SEASONS.items():
        known = [d for d in dates if d]
        assert known == sorted(set(known))
        assert season[:4] == str(known[0].year)
    with pytest.raises(ValueError, match="2026-27"):
        phase_dates("2026-27", "playoffs")


@pytest.mark.db
def test_a_database_with_the_old_column_names_is_renamed_with_its_rows(conn):
    load_day(conn, DAY, "url", "sha", [Row("2026-27", DAY, "07:00", "DET@WAS", "DET", "Test Guard",
             "Out", "Injury", "Left Calf", "Strain")], [])
    conn.execute("ALTER TABLE injury_report RENAME COLUMN injury TO body_area")
    conn.execute("ALTER TABLE injury_report RENAME COLUMN type TO severity")
    for _ in range(2):  # the second time there is nothing to rename
        migrate(conn)
        assert conn.execute("SELECT injury, type FROM injury_report").fetchall() == [
            ("Left Calf", "Strain")]
