"""Ask every endpoint for real tables that dbt built, so the API and dbt cannot drift apart.

    pytest tests/api_contract.py      # needs DATABASE_URL, after dbt build

test_api.py makes its own small tables, so it would not notice a column renamed in dbt. This does.
It only reads. Plain `pytest` skips it because of its name: that run has no tables from dbt.
"""

from contextlib import contextmanager

import pytest
from fastapi.testclient import TestClient

from baseline_sports.api import app, connect

client = TestClient(app)

# The API describes its own endpoints, so a new one is checked without adding it here.
ENDPOINTS = {path: methods["get"] for path, methods in app.openapi()["paths"].items()}

# A value for every filter. A new kind of filter fails with a KeyError until it is added.
FILTERS = {
    "limit": 1, "offset": 1, "search": "a", "is_in_nba": True, "is_recurrent": True,
    "body_part": "Knee", "season": "2025-26", "team": "DET", "game_type": "Regular Season",
    "player_id": "1", "injury_id": "1-20251105", "status": "Out", "reason": "Injury",
    "date_from": "2021-10-01", "date_to": "2030-01-01",
}


# A season and a player that are in the data, to fill in addresses such as /seasons/{season}/teams.
@pytest.fixture(scope="module")
def known():
    return {
        "season": client.get("/seasons").json()[0],
        "player_id": client.get("/injuries").json()["items"][0]["player_id"],
    }


# FastAPI also checks each answer against its model, so a missing column or a new null fails here.
@pytest.mark.parametrize("path", ENDPOINTS)
def test_it_has_an_answer(path, known):
    response = client.get(path.format(**known))
    assert response.status_code == 200
    answer = response.json()
    assert answer["items"] if "items" in answer else answer


@pytest.mark.parametrize(("path", "name"), [
    (path, parameter["name"]) for path, endpoint in ENDPOINTS.items()
    for parameter in endpoint.get("parameters", []) if parameter["in"] == "query"])
def test_every_filter_works(path, name, known):
    response = client.get(path.format(**known), params={name: FILTERS[name]})
    assert response.status_code == 200


# /player-games puts two tables together. Every row of the reports must come through, once.
def test_no_report_row_is_lost():
    with contextmanager(connect)() as conn:
        rows = conn.execute("SELECT count(*) AS n FROM analytics.fct_player_games").fetchone()["n"]
    assert client.get("/player-games").json()["total"] == rows
