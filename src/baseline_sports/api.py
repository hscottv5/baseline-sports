"""The API: read the tables dbt built and return them as JSON.

Start it with `python -m uvicorn baseline_sports.api:app --reload`, then open
http://localhost:8000/docs to try every endpoint in the browser.

What happens on each request:

1. FastAPI matches the address to a function below, and checks the input, such as the season.
2. connect() opens a read-only connection to the database for that one request.
3. The function runs one SELECT.
4. The response model checks every row, and FastAPI sends it as JSON.

Nothing here writes to the database or works out a number. dbt has already done that.
"""

import os
from typing import Annotated

import psycopg
from dotenv import find_dotenv, load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Path
from fastapi.responses import JSONResponse
from psycopg.rows import dict_row
from pydantic import BaseModel

app = FastAPI(
    title="Baseline Sports",
    description="NBA injury history. Injury data: NBA.com injury reports. "
                "Schedule, roster and draft data: SportsDataverse, CC BY 4.0.",
)


# --- The database ---
# FastAPI calls this before each endpoint that asks for a Database, and closes the connection after.
def connect():
    """Open a read-only connection for one request."""
    # The address comes from .env, the same as for the `baseline` commands.
    load_dotenv(find_dotenv(usecwd=True))
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        raise HTTPException(503, "DATABASE_URL is not set. Copy .env.example to .env first.")
    # dict_row returns each row as {column: value}, which the response models read by name.
    with psycopg.connect(database_url, row_factory=dict_row, connect_timeout=5) as conn:
        # Postgres itself refuses any write on this connection.
        conn.read_only = True
        yield conn


# An endpoint with a parameter of this type is given a connection.
Database = Annotated[psycopg.Connection, Depends(connect)]


# --- When something is wrong ---
# Both of these are 503, "not available right now", because the request itself was fine.
@app.exception_handler(psycopg.OperationalError)
def database_is_down(request, error):
    # The real error can name the server and user, so it is not sent.
    return JSONResponse({"detail": "The database is not available."}, 503)


@app.exception_handler(psycopg.errors.UndefinedTable)
def tables_are_missing(request, error):
    return JSONResponse({"detail": "The tables are not built yet. Run dbt build first."}, 503)


# --- The input ---
# A season such as 2025-26. FastAPI answers 422 for anything of another shape.
Season = Annotated[str, Path(pattern=r"^\d{4}-\d{2}$", examples=["2025-26"])]


# --- The responses ---
# Each class lists the fields of one row, with the same names as the dbt columns. A field that is
# missing or has the wrong type is an error here, so a wrong shape is never sent.
class Health(BaseModel):
    status: str


class TeamSeason(BaseModel):
    season: str
    team: str
    team_games: int
    games_lost_to_injury: int
    games_lost_to_illness: int
    injury_games_lost_per_team_game: float
    illness_games_lost_per_team_game: float


class BodyPartSeason(BaseModel):
    season: str
    body_part: str
    injuries: int
    recurrent_injuries: int
    games_lost_to_injury: int
    games_lost_per_injury: float


# --- The endpoints ---
# The text under each function's name is what the /docs page shows for it.
@app.get("/health")
def health(conn: Database) -> Health:
    """Whether the API can reach the database."""
    conn.execute("SELECT 1")
    return Health(status="ok")


@app.get("/seasons")
def seasons(conn: Database) -> list[str]:
    """The seasons you can ask for, newest first."""
    rows = conn.execute(
        "SELECT DISTINCT season FROM analytics.team_season_injuries ORDER BY season DESC")
    return [row["season"] for row in rows]


@app.get("/seasons/{season}/teams")
def season_teams(season: Season, conn: Database) -> list[TeamSeason]:
    """Every team's games lost in one regular season, highest injury rate first."""
    # %s keeps the season apart from the SQL, so typed text can never run as a command.
    rows = conn.execute(
        """SELECT * FROM analytics.team_season_injuries
           WHERE season = %s
           ORDER BY injury_games_lost_per_team_game DESC, team""",
        (season,)).fetchall()
    # Every loaded season has teams, so no rows means there is no such season.
    if not rows:
        raise HTTPException(404, f"There is no data for the season {season}.")
    return rows


@app.get("/seasons/{season}/body-parts")
def season_teams_body_parts(season: Season, conn: Database) -> list[BodyPartSeason]:
    """Body part injuries, re-aggravations and games lost in a season, most games lost first."""
    # %s keeps the season apart from the SQL, so typed text can never run as a command.
    rows = conn.execute(
        """SELECT * FROM analytics.body_part_season_injuries
           WHERE season = %s
           ORDER BY games_lost_to_injury DESC, body_part""",
        (season,)).fetchall()
    # Every loaded season has body parts, so no rows means there is no such season.
    if not rows:
        raise HTTPException(404, f"There is no data for the season {season}.")
    return rows
