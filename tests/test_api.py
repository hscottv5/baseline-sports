"""The API, against a real Postgres with a few made-up rows in place of the tables dbt builds."""

import os
from datetime import UTC, datetime

import psycopg
import pytest
from fastapi.testclient import TestClient

from baseline_sports.api import app, connect

pytestmark = pytest.mark.db


# The database, with only the columns and types that dbt gives these tables.
@pytest.fixture
def analytics(conn):
    conn.execute("DROP SCHEMA IF EXISTS analytics CASCADE")
    conn.execute("""
        CREATE SCHEMA analytics;
        CREATE TABLE analytics.team_season_injuries (
            season text, team text, team_games bigint, games_lost_to_injury bigint,
            games_lost_to_illness bigint, injury_games_lost_per_team_game numeric,
            illness_games_lost_per_team_game numeric);
        INSERT INTO analytics.team_season_injuries VALUES
            ('2024-25', 'AAA', 82, 82, 0, 1.00, 0.00),
            ('2025-26', 'AAA', 10, 15, 2, 1.50, 0.20),
            ('2025-26', 'CCC', 10, 25, 0, 2.50, 0.00),
            ('2025-26', 'BBB', 10, 25, 1, 2.50, 0.10);
        CREATE TABLE analytics.body_part_season_injuries (
            season text, body_part text, injuries bigint, new_injuries bigint,
            recurrent_injuries bigint, games_lost_to_injury bigint, games_lost_per_injury numeric);
        INSERT INTO analytics.body_part_season_injuries VALUES
            ('2024-25', 'Knee', 3, 2, 1, 6, 2.0),
            ('2025-26', 'Back', 1, 1, 0, 10, 10.0),
            ('2025-26', 'Knee', 6, 4, 2, 30, 5.0),
            ('2025-26', 'Ankle', 4, 3, 1, 10, 2.5);
        CREATE TABLE analytics.stg_players (
            player_id text, player_name text, date_of_birth date, height_inches integer,
            weight_pounds integer, position text, college text, drafted_team text,
            draft_year integer, draft_round integer, pick_number integer, is_undrafted boolean,
            seasons_of_experience integer, is_in_nba boolean);
        INSERT INTO analytics.stg_players VALUES
            ('1', 'Alex Sample', '1999-06-08', 75, 200, 'G', 'Sample State', 'SEA', 2022, 1, 24,
             false, 4, true),
            ('2', 'Bo Šample', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, true, NULL,
             false),
            ('3', 'Cy Other', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, true, NULL,
             true);
        CREATE TABLE analytics.fct_injuries (
            injury_id text, player_id text, player_name text, position text, body_part text,
            side text, injury_details text, first_date date, last_date date, games_listed integer,
            is_recurrent boolean, injury_parent_id text, games_lost_to_injury bigint,
            games_lost_to_illness bigint);
        INSERT INTO analytics.fct_injuries VALUES
            ('1-20251101', '1', 'Alex Sample', 'G', 'Knee', 'Left', 'Left Knee Sprain',
             '2025-11-01', '2025-11-05', 3, false, NULL, 2, 0),
            ('1-20260110', '1', 'Alex Sample', 'G', 'Knee', 'Left', 'Left Knee Soreness',
             '2026-01-10', '2026-01-10', 1, true, '1-20251101', 1, 0),
            ('2-20251101', '2', 'Bo Šample', NULL, 'Illness', NULL, NULL,
             '2025-11-01', '2025-11-01', 1, false, NULL, 0, 1);
        CREATE TABLE analytics.stg_games (
            season text, game_date date, matchup text, away_team text, home_team text,
            game_type text, round text, game_status text, is_regular_season boolean);
        INSERT INTO analytics.stg_games VALUES
            ('2024-25', '2025-04-20', 'AAA@CCC', 'AAA', 'CCC', 'Playoffs', 'East 1st Round',
             'Final', false),
            ('2025-26', '2025-11-01', 'BBB@AAA', 'BBB', 'AAA', 'Regular Season', NULL, 'Final',
             true),
            ('2025-26', '2025-11-01', 'AAA@CCC', 'AAA', 'CCC', 'NBA Cup', 'Group Play', 'Final',
             true);
        CREATE TABLE analytics.fct_player_games (
            season text, game_date date, matchup text, team text, player_name text, player_id text,
            injury_id text, game_type text, is_regular_season boolean, status text, reason text,
            injury text, injury_type text, side text, injury_details text, is_counted_game boolean,
            is_lost_to_injury boolean, is_lost_to_illness boolean);
        INSERT INTO analytics.fct_player_games VALUES
            ('2025-26', '2025-11-01', 'AAA@CCC', 'AAA', 'Alex Sample', '1', '1-20251101',
             'NBA Cup', true, 'Out', 'Injury', 'Knee', 'Sprain', 'Left', 'Left Knee Sprain', true,
             true, false),
            ('2025-26', '2025-11-01', 'AAA@CCC', 'CCC', 'Bo Sample', '2', '2-20251101',
             'NBA Cup', true, 'Out', 'Illness', 'Illness', NULL, NULL, 'Illness', true, false,
             true),
            ('2025-26', '2025-11-03', 'AAA@BBB', 'AAA', 'Alex Sample', '1', NULL, NULL, NULL,
             'Questionable', 'Rest', NULL, NULL, NULL, NULL, false, false, false),
            ('2024-25', '2025-01-05', 'AAA@BBB', 'AAA', 'Alex Sample', '1', NULL,
             'Regular Season', true, NULL, 'Rest', NULL, NULL, NULL, NULL, true, false, false);
        -- The real one repeats most of these columns. The API needs only the last two.
        CREATE TABLE analytics.stg_injury_reports AS
            SELECT game_date, matchup, team, player_name, status, '07:00 (ET)' AS game_time,
                CASE WHEN injury_id IS NOT NULL THEN date '2025-11-01' END AS season_first_date
            FROM analytics.fct_player_games;
        CREATE TABLE analytics.stg_source_reports (
            report_date date, url text, sha256 text, row_count integer, loaded_at timestamptz);
        INSERT INTO analytics.stg_source_reports VALUES
            ('2025-11-01', 'https://example.com/1.pdf', 'aaa', 2, '2025-12-01 12:00+00'),
            ('2025-11-03', 'https://example.com/3.pdf', 'bbb', 1, '2025-12-01 12:00+00');
        CREATE TABLE analytics.stg_teams_not_submitted (game_date date, matchup text, team text);
        INSERT INTO analytics.stg_teams_not_submitted VALUES
            ('2025-11-01', 'BBB@AAA', 'BBB'), ('2025-11-03', 'AAA@BBB', 'BBB');
    """)
    yield conn
    conn.execute("DROP SCHEMA IF EXISTS analytics CASCADE")


# TestClient calls the API without starting a server.
@pytest.fixture
def client(analytics, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", os.environ["TEST_DATABASE_URL"])
    return TestClient(app)


def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_seasons_are_listed_once_newest_first(client):
    assert client.get("/seasons").json() == ["2025-26", "2024-25"]


def test_teams_are_sorted_by_injury_rate_then_name(client):
    response = client.get("/seasons/2025-26/teams")
    assert response.status_code == 200
    assert [row["team"] for row in response.json()] == ["BBB", "CCC", "AAA"]


def test_a_team_has_every_field_and_the_rates_are_numbers(client):
    assert client.get("/seasons/2024-25/teams").json() == [{
        "season": "2024-25", "team": "AAA", "team_games": 82, "games_lost_to_injury": 82,
        "games_lost_to_illness": 0, "injury_games_lost_per_team_game": 1.0,
        "illness_games_lost_per_team_game": 0.0}]


# Back has the highest average and Knee the highest total, so this fails if the two are mixed up.
def test_body_parts_are_sorted_by_games_lost_then_name(client):
    response = client.get("/seasons/2025-26/body-parts")
    assert response.status_code == 200
    assert [row["body_part"] for row in response.json()] == ["Knee", "Ankle", "Back"]


def test_a_body_part_has_every_field_and_the_average_is_a_number(client):
    assert client.get("/seasons/2024-25/body-parts").json() == [{
        "season": "2024-25", "body_part": "Knee", "injuries": 3, "new_injuries": 2,
        "recurrent_injuries": 1, "games_lost_to_injury": 6, "games_lost_per_injury": 2.0}]


@pytest.mark.parametrize("table", ["teams", "body-parts"])
def test_an_unknown_season_is_not_found(client, table):
    response = client.get(f"/seasons/1999-00/{table}")
    assert response.status_code == 404
    assert "1999-00" in response.json()["detail"]


@pytest.mark.parametrize("table", ["teams", "body-parts"])
@pytest.mark.parametrize("season", ["2025", "2025-2026", "latest", "2025-26'--"])
def test_a_badly_formed_season_is_refused(client, season, table):
    assert client.get(f"/seasons/{season}/{table}").status_code == 422


# --- Players ---
def names(response):
    assert response.status_code == 200
    return [row["player_name"] for row in response.json()["items"]]


def test_a_player_has_every_field_and_missing_ones_are_null(client):
    alex, bo, _ = client.get("/players").json()["items"]
    assert alex == {
        "player_id": "1", "player_name": "Alex Sample", "date_of_birth": "1999-06-08",
        "height_inches": 75, "weight_pounds": 200, "position": "G", "college": "Sample State",
        "drafted_team": "SEA", "draft_year": 2022, "draft_round": 1, "pick_number": 24,
        "is_undrafted": False, "seasons_of_experience": 4, "is_in_nba": True}
    assert bo["college"] is None


@pytest.mark.parametrize(("query", "expected"), [
    ("", ["Alex Sample", "Bo Šample", "Cy Other"]),
    # Any part of the name, whatever its capital letters and accents.
    ("search=sample", ["Alex Sample", "Bo Šample"]),
    ("search=%C5%A0AMP", ["Alex Sample", "Bo Šample"]),
    ("search=sample&is_in_nba=true", ["Alex Sample"]),
    ("search=nobody", []),
    # These mean "anything" in a LIKE search. Here they are only letters.
    ("search=%25", []),
    ("search=_", []),
])
def test_players_can_be_searched(client, query, expected):
    assert names(client.get(f"/players?{query}")) == expected


def test_pages_do_not_overlap_and_the_total_counts_them_all(client):
    first = client.get("/players?limit=2")
    assert names(first) == ["Alex Sample", "Bo Šample"]
    assert {**first.json(), "items": None} == {"total": 3, "limit": 2, "offset": 0, "items": None}
    assert names(client.get("/players?limit=2&offset=2")) == ["Cy Other"]
    # Past the end is an empty page, not an error.
    past = client.get("/players?offset=100")
    assert names(past) == [] and past.json()["total"] == 3


@pytest.mark.parametrize("query", [
    "limit=0", "limit=501", "limit=ten", "offset=-1", "search=", "search=%00", "is_in_nba=maybe"])
def test_a_badly_formed_question_is_refused(client, query):
    assert client.get(f"/players?{query}").status_code == 422


def test_a_players_injuries_are_newest_first_and_show_what_came_back(client):
    response = client.get("/players/1/injuries")
    assert response.status_code == 200
    again, first = response.json()
    assert first == {
        "injury_id": "1-20251101", "player_id": "1", "player_name": "Alex Sample",
        "position": "G", "body_part": "Knee", "side": "Left",
        "injury_details": "Left Knee Sprain", "first_date": "2025-11-01",
        "last_date": "2025-11-05", "games_listed": 3, "is_recurrent": False,
        "injury_parent_id": None, "games_lost_to_injury": 2, "games_lost_to_illness": 0}
    assert again["is_recurrent"] and again["injury_parent_id"] == first["injury_id"]


def test_a_player_without_injuries_is_not_the_same_as_no_player(client):
    healthy = client.get("/players/3/injuries")
    assert (healthy.status_code, healthy.json()) == (200, [])
    assert client.get("/players/999/injuries").status_code == 404
    assert client.get("/players/alex/injuries").status_code == 422


# --- Injuries and games ---
# The answers are told apart by one field of each row.
def found(client, path, field):
    response = client.get(path)
    assert response.status_code == 200
    assert response.json()["total"] == len(response.json()["items"])
    return [row[field] for row in response.json()["items"]]


@pytest.mark.parametrize(("query", "expected"), [
    ("", ["1-20260110", "1-20251101", "2-20251101"]),
    ("body_part=Knee", ["1-20260110", "1-20251101"]),
    ("is_recurrent=true", ["1-20260110"]),
    ("date_from=2025-11-02", ["1-20260110"]),
    # Both ends are included.
    ("date_from=2025-11-01&date_to=2025-11-01&body_part=Illness", ["2-20251101"]),
])
def test_injuries_can_be_filtered(client, query, expected):
    assert found(client, f"/injuries?{query}", "injury_id") == expected


@pytest.mark.parametrize(("query", "expected"), [
    ("", ["AAA@CCC", "BBB@AAA", "AAA@CCC"]),
    ("season=2024-25", ["AAA@CCC"]),
    ("team=BBB", ["BBB@AAA"]),  # away
    ("season=2025-26&team=AAA", ["AAA@CCC", "BBB@AAA"]),  # away, then home
    ("game_type=NBA Cup", ["AAA@CCC"]),
    ("date_to=2025-04-20", ["AAA@CCC"]),
    ("team=ZZZ", []),
])
def test_games_can_be_filtered(client, query, expected):
    assert found(client, f"/games?{query}", "matchup") == expected


def test_a_game_has_every_field(client):
    assert client.get("/games?game_type=Playoffs").json()["items"] == [{
        "season": "2024-25", "game_date": "2025-04-20", "matchup": "AAA@CCC", "away_team": "AAA",
        "home_team": "CCC", "game_type": "Playoffs", "round": "East 1st Round",
        "game_status": "Final", "is_regular_season": False}]


@pytest.mark.parametrize("path", [
    "/injuries?date_from=yesterday", "/injuries?date_to=2025-02-30", "/injuries?is_recurrent=x",
    "/games?season=2025", "/games?team=det", "/games?game_type=Friendly",
    "/player-games?status=Injured", "/player-games?player_id=alex"])
def test_a_badly_formed_filter_is_refused(client, path):
    assert client.get(path).status_code == 422


# --- The rows of the injury reports ---
ALEX, BO, POSTPONED, LAST_SEASON = (
    ["2025-11-01", "Alex Sample"], ["2025-11-01", "Bo Sample"], ["2025-11-03", "Alex Sample"],
    ["2025-01-05", "Alex Sample"])


@pytest.mark.parametrize(("query", "expected"), [
    ("", [POSTPONED, ALEX, BO, LAST_SEASON]),
    ("season=2024-25", [LAST_SEASON]),
    ("team=CCC", [BO]),
    ("player_id=1", [POSTPONED, ALEX, LAST_SEASON]),
    ("injury_id=1-20251101", [ALEX]),
    ("status=Out", [ALEX, BO]),
    ("reason=Rest", [POSTPONED, LAST_SEASON]),
    ("date_from=2025-11-01&date_to=2025-11-02", [ALEX, BO]),
    # Filters add up.
    ("player_id=1&status=Out&reason=Injury", [ALEX]),
    ("player_id=1&team=CCC", []),
])
def test_report_rows_can_be_filtered(client, query, expected):
    rows = client.get(f"/player-games?{query}").json()
    assert [[row["game_date"], row["player_name"]] for row in rows["items"]] == expected
    assert rows["total"] == len(expected)


def test_a_report_row_has_every_field(client):
    assert client.get("/player-games?injury_id=1-20251101").json()["items"] == [{
        "season": "2025-26", "game_date": "2025-11-01", "game_time": "07:00 (ET)",
        "matchup": "AAA@CCC", "team": "AAA", "player_name": "Alex Sample", "player_id": "1",
        "injury_id": "1-20251101", "season_first_date": "2025-11-01", "game_type": "NBA Cup",
        "is_regular_season": True, "status": "Out", "reason": "Injury", "injury": "Knee",
        "injury_type": "Sprain", "side": "Left", "injury_details": "Left Knee Sprain",
        "is_counted_game": True, "is_lost_to_injury": True, "is_lost_to_illness": False}]


# --- Load records ---
@pytest.mark.parametrize(("path", "field"), [
    ("/report-days", "report_date"), ("/teams-not-submitted", "game_date")])
def test_load_records_are_newest_first_and_can_be_filtered(client, path, field):
    assert found(client, path, field) == ["2025-11-03", "2025-11-01"]
    assert found(client, f"{path}?date_from=2025-11-02", field) == ["2025-11-03"]
    assert found(client, f"{path}?date_to=2025-11-02", field) == ["2025-11-01"]


def test_load_records_have_every_field(client):
    day = client.get("/report-days").json()["items"][0]
    # The hour depends on the time zone of the database, so compare the moment.
    assert datetime.fromisoformat(day.pop("loaded_at")) == datetime(2025, 12, 1, 12, tzinfo=UTC)
    assert day == {"report_date": "2025-11-03", "url": "https://example.com/3.pdf",
                   "sha256": "bbb", "row_count": 1}
    assert client.get("/teams-not-submitted").json()["items"][0] == {
        "game_date": "2025-11-03", "matchup": "AAA@BBB", "team": "BBB"}


# --- When something is wrong ---
def test_it_says_when_dbt_has_not_run(client, analytics):
    analytics.execute("DROP SCHEMA analytics CASCADE")
    response = client.get("/seasons")
    assert response.status_code == 503
    assert "dbt build" in response.json()["detail"]


def test_it_says_when_the_database_is_down_without_naming_it(client, monkeypatch):
    # Nothing listens on port 1.
    monkeypatch.setenv("DATABASE_URL", "postgresql://someone:secret@localhost:1/private")
    response = client.get("/health")
    assert response.status_code == 503
    assert response.json() == {"detail": "The database is not available."}


def test_it_says_when_there_is_no_database_url(client, monkeypatch, tmp_path):
    # An empty folder, so that a real .env is not found.
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("DATABASE_URL")
    response = client.get("/health")
    assert response.status_code == 503
    assert ".env" in response.json()["detail"]


def test_the_connection_cannot_write(client):
    connection = connect()
    with pytest.raises(psycopg.errors.ReadOnlySqlTransaction):
        next(connection).execute("DELETE FROM analytics.team_season_injuries")
    connection.close()
