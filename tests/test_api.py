"""The API, against a real Postgres with a few made-up rows in place of the tables dbt builds."""

import os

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
            season text, body_part text, injuries bigint, recurrent_injuries bigint,
            games_lost_to_injury bigint, games_lost_per_injury numeric);
        INSERT INTO analytics.body_part_season_injuries VALUES
            ('2024-25', 'Knee', 2, 1, 5, 2.5),
            ('2025-26', 'Back', 1, 0, 10, 10.0),
            ('2025-26', 'Knee', 6, 2, 30, 5.0),
            ('2025-26', 'Ankle', 4, 1, 10, 2.5);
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
        "season": "2024-25", "body_part": "Knee", "injuries": 2, "recurrent_injuries": 1,
        "games_lost_to_injury": 5, "games_lost_per_injury": 2.5}]


@pytest.mark.parametrize("table", ["teams", "body-parts"])
def test_an_unknown_season_is_not_found(client, table):
    response = client.get(f"/seasons/1999-00/{table}")
    assert response.status_code == 404
    assert "1999-00" in response.json()["detail"]


@pytest.mark.parametrize("table", ["teams", "body-parts"])
@pytest.mark.parametrize("season", ["2025", "2025-2026", "latest", "2025-26'--"])
def test_a_badly_formed_season_is_refused(client, season, table):
    assert client.get(f"/seasons/{season}/{table}").status_code == 422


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
