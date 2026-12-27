"""The API: read the tables dbt built and return them as JSON.

Start it with `python -m uvicorn baseline_sports.api:app --reload`, then open
http://localhost:8000/docs to try every endpoint in the browser.

What happens on each request:

1. FastAPI matches the address to a function below, and checks the input, such as the season.
2. connect() opens a read-only connection to the database for that one request.
3. The function runs a SELECT. Long lists are sent a page at a time, by read_page().
4. The response model checks every row, and FastAPI sends it as JSON.

Nothing here writes to the database or works out a number. dbt has already done that.
"""

import os
from datetime import date, datetime
from typing import Annotated, Generic, Literal, TypeVar

import psycopg
from dotenv import find_dotenv, load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Path, Query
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
# The first two are 503, "not available right now", because the request itself was fine.
@app.exception_handler(psycopg.OperationalError)
def database_is_down(request, error):
    # The real error can name the server and user, so it is not sent.
    return JSONResponse({"detail": "The database is not available."}, 503)


@app.exception_handler(psycopg.errors.UndefinedTable)
def tables_are_missing(request, error):
    return JSONResponse({"detail": "The tables are not built yet. Run dbt build first."}, 503)


# Text that Postgres cannot even read, such as a zero byte. That is a bad request, so 422.
@app.exception_handler(psycopg.DataError)
def text_is_not_valid(request, error):
    return JSONResponse({"detail": "One of the values is not valid text."}, 422)


# --- The input ---
# A season such as 2025-26. FastAPI answers 422 for anything of another shape.
Season = Annotated[str, Path(pattern=r"^\d{4}-\d{2}$", examples=["2025-26"])]
PlayerId = Annotated[str, Path(pattern=r"^\d+$", description="The NBA's own ID, from /players.")]
Search = Annotated[str | None, Query(min_length=1, description="Part of a name, such as curry.")]

# The same two as filters, in ?season=2025-26, where they can be left out.
SeasonFilter = Annotated[str | None, Query(pattern=r"^\d{4}-\d{2}$", examples=["2025-26"])]
PlayerIdFilter = Annotated[str | None, Query(pattern=r"^\d+$")]
Team = Annotated[str | None, Query(pattern=r"^[A-Z]{3}$", description="Three letters: DET.")]
DateFrom = Annotated[date | None, Query(description="This day or later: 2025-11-05.")]
DateTo = Annotated[date | None, Query(description="This day or earlier.")]
# Only these values are allowed, and /docs shows them as a list to pick from.
GameType = Literal["Regular Season", "NBA Cup", "Play-In", "Playoffs"]
Status = Literal["Out", "Doubtful", "Questionable", "Probable", "Available"]


# Which page of a long list to send. An endpoint with a parameter of type Paging gets these two.
class PageChoice(BaseModel):
    limit: int
    offset: int


def page_choice(
    limit: Annotated[int, Query(ge=1, le=500, description="How many rows to send.")] = 50,
    offset: Annotated[int, Query(ge=0, le=1_000_000, description="How many to skip first.")] = 0,
):
    return PageChoice(limit=limit, offset=offset)


Paging = Annotated[PageChoice, Depends(page_choice)]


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
    new_injuries: int
    recurrent_injuries: int
    games_lost_to_injury: int
    games_lost_per_injury: float


# Fields that can be null are the ones the reports or rosters leave out.
class Player(BaseModel):
    player_id: str
    player_name: str
    date_of_birth: date | None
    height_inches: int | None
    weight_pounds: int | None
    position: str | None
    college: str | None
    drafted_team: str | None
    draft_year: int | None
    draft_round: int | None
    pick_number: int | None
    is_undrafted: bool
    seasons_of_experience: int | None
    is_in_nba: bool


class Injury(BaseModel):
    injury_id: str
    player_id: str
    player_name: str
    position: str | None
    body_part: str
    side: str | None
    injury_details: str | None
    first_date: date
    last_date: date
    games_listed: int
    is_recurrent: bool
    injury_parent_id: str | None
    games_lost_to_injury: int
    games_lost_to_illness: int


class PlayerGame(BaseModel):
    season: str
    game_date: date
    game_time: str | None
    matchup: str
    team: str
    player_name: str
    player_id: str | None
    injury_id: str | None
    season_first_date: date | None
    game_type: str | None
    is_regular_season: bool | None
    status: str | None
    reason: str | None
    injury: str | None
    injury_type: str | None
    side: str | None
    injury_details: str | None
    is_counted_game: bool
    is_lost_to_injury: bool
    is_lost_to_illness: bool


class Game(BaseModel):
    season: str
    game_date: date
    matchup: str
    away_team: str
    home_team: str
    game_type: str
    round: str | None
    game_status: str | None
    is_regular_season: bool


class ReportDay(BaseModel):
    report_date: date
    url: str
    sha256: str
    row_count: int
    loaded_at: datetime


class TeamNotSubmitted(BaseModel):
    game_date: date
    matchup: str
    team: str


# One page of a long list. Page[Player] is a page whose items are players.
Item = TypeVar("Item")


class Page(BaseModel, Generic[Item]):
    total: int  # rows that match, on every page together
    limit: int
    offset: int
    items: list[Item]


# --- Reading a page ---
# Every long list works the same way, so the SQL for it is written once.
def read_page(conn, table, filters, order, paging):
    """Return one page of the table, as the fields of Page.

    filters: (condition, value) pairs. A pair whose value is None was not asked for, so it is left
    out. table, order and the conditions are always written in this file. Only the values come from
    the request, and they go in through %s.
    """
    used = [(condition, value) for condition, value in filters if value is not None]
    where = " AND ".join(condition for condition, _ in used) or "true"
    values = [value for _, value in used]
    # The total first, then the rows of this page. order must never tie, or a row could be on two
    # pages.
    total = conn.execute(f"SELECT count(*) AS total FROM {table} WHERE {where}", values).fetchone()
    items = conn.execute(
        f"SELECT * FROM {table} WHERE {where} ORDER BY {order} LIMIT %s OFFSET %s",
        [*values, paging.limit, paging.offset]).fetchall()
    return {**total, "limit": paging.limit, "offset": paging.offset, "items": items}


# Small letters without accents, so that vucevic finds Vučević. NFD splits a letter from its accent.
def plain(text):
    """The SQL that simplifies a column, or a %s."""
    return rf"lower(regexp_replace(normalize({text}, NFD), '[\u0300-\u036f]', '', 'g'))"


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
    """Body part injuries, new and recurrent, and games lost in a season, most games lost first."""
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


@app.get("/players")
def players(
    conn: Database, paging: Paging, search: Search = None, is_in_nba: bool | None = None,
) -> Page[Player]:
    """Players and all their details, by name."""
    return read_page(conn, "analytics.stg_players", [
        (f"strpos({plain('player_name')}, {plain('%s::text')}) > 0", search),
        ("is_in_nba = %s", is_in_nba),
    ], "player_name, player_id", paging)


@app.get("/players/{player_id}/injuries")
def player_injuries(player_id: PlayerId, conn: Database) -> list[Injury]:
    """One player's injuries, newest first."""
    rows = conn.execute(
        """SELECT * FROM analytics.fct_injuries
           WHERE player_id = %s
           ORDER BY first_date DESC""",
        (player_id,)).fetchall()
    # No rows can also mean a player who was never hurt, so look the player up before saying 404.
    if not rows and not conn.execute(
            "SELECT 1 FROM analytics.stg_players WHERE player_id = %s", (player_id,)).fetchone():
        raise HTTPException(404, f"There is no player with the ID {player_id}.")
    return rows


@app.get("/injuries")
def injuries(
    conn: Database, paging: Paging, body_part: str | None = None,
    is_recurrent: bool | None = None, date_from: DateFrom = None, date_to: DateTo = None,
) -> Page[Injury]:
    """Every injury, newest first. The dates are for the day an injury started."""
    return read_page(conn, "analytics.fct_injuries", [
        ("body_part = %s", body_part),
        ("is_recurrent = %s", is_recurrent),
        ("first_date >= %s", date_from),
        ("first_date <= %s", date_to),
    ], "first_date DESC, injury_id", paging)


@app.get("/games")
def games(
    conn: Database, paging: Paging, season: SeasonFilter = None, team: Team = None,
    game_type: GameType | None = None, date_from: DateFrom = None, date_to: DateTo = None,
) -> Page[Game]:
    """The schedule, newest first, with postponed games and games still to come."""
    return read_page(conn, "analytics.stg_games", [
        ("season = %s", season),
        ("%s IN (away_team, home_team)", team),
        ("game_type = %s", game_type),
        ("game_date >= %s", date_from),
        ("game_date <= %s", date_to),
    ], "game_date DESC, matchup", paging)


# fct_player_games has every row of the reports, and marks the games lost. Two columns are only in
# the report: the game's time, and the first day the injury was listed that season.
PLAYER_GAMES = """analytics.fct_player_games
    JOIN (SELECT game_date, matchup, team, player_name, game_time, season_first_date
          FROM analytics.stg_injury_reports) AS report
    USING (game_date, matchup, team, player_name)"""


@app.get("/player-games")
def player_games(
    conn: Database, paging: Paging, season: SeasonFilter = None, team: Team = None,
    player_id: PlayerIdFilter = None, injury_id: str | None = None, status: Status | None = None,
    reason: str | None = None, date_from: DateFrom = None, date_to: DateTo = None,
) -> Page[PlayerGame]:
    """Every row of the injury reports: one player on one game's report, newest first."""
    return read_page(conn, PLAYER_GAMES, [
        ("season = %s", season),
        ("team = %s", team),
        ("player_id = %s", player_id),
        ("injury_id = %s", injury_id),
        ("status = %s", status),
        ("reason = %s", reason),
        ("game_date >= %s", date_from),
        ("game_date <= %s", date_to),
    ], "game_date DESC, matchup, team, player_name", paging)


@app.get("/report-days")
def report_days(
    conn: Database, paging: Paging, date_from: DateFrom = None, date_to: DateTo = None,
) -> Page[ReportDay]:
    """The NBA report behind each day of data, newest first: its address and when it was loaded."""
    return read_page(conn, "analytics.stg_source_reports", [
        ("report_date >= %s", date_from),
        ("report_date <= %s", date_to),
    ], "report_date DESC", paging)


@app.get("/teams-not-submitted")
def teams_not_submitted(
    conn: Database, paging: Paging, date_from: DateFrom = None, date_to: DateTo = None,
) -> Page[TeamNotSubmitted]:
    """Teams that had not sent in their injuries when the report came out, newest first."""
    return read_page(conn, "analytics.stg_teams_not_submitted", [
        ("game_date >= %s", date_from),
        ("game_date <= %s", date_to),
    ], "game_date DESC, matchup, team", paging)
