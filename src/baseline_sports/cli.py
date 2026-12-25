"""Command line: load the reports, load the schedule, add IDs, and check the result.

Where each command's work happens, in the order to run them:

1. baseline load     load(), then fetch.py, parse.py, transform.py (with terms.py and
                     classify.py), db.load_day
2. baseline games    refresh_games(), then schedule.py and db.load_games
3. baseline ids      refresh_ids(), then players.py, db.assign_ids and injuries.py
4. baseline players  refresh_players(), then details.py and db.save_details
5. baseline check    show_checks(), then check.py

The functions take `out`, which is print unless a test wants to read the messages.
"""

import argparse
import hashlib
import os
import sys
from dataclasses import fields
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import psycopg
import requests
from dotenv import find_dotenv, load_dotenv

from .check import run_checks
from .db import assign_ids, load_day, load_games, loaded_days, migrate, save_details
from .details import Details, fetch_details
from .fetch import FetchError, fetch_last_report
from .parse import ParseError, parse_report
from .players import fetch_players
from .schedule import fetch_schedule
from .seasons import PHASES, SEASONS, phase_dates
from .transform import NA, build_rows


# --- 1. baseline load ---
# List the days to load, from start to end, leaving out today and later.
def days_to_load(start, end, today):
    """Finished days only: until midnight Eastern a day's last report is not out yet."""
    end = min(end, today - timedelta(days=1))
    return [start + timedelta(days=n) for n in range((end - start).days + 1)]


# The whole extract, transform, load for one day. load() below calls this once per day.
def process_day(conn, day, folder, session):
    """Fetch, read and load one day. Return the number of rows, or None if there was no report."""
    # Extract: the PDF, from data/pdfs if it was downloaded before.
    report_file = fetch_last_report(day, folder, session)
    if report_file is None:
        return None
    # Extract: read the table inside the PDF.
    report = parse_report(report_file.path)
    # A file published under the wrong date must not overwrite a good day.
    if report.report_date != day:
        raise ParseError(f"the file for {day} says it is for {report.report_date}")
    # Transform: one clean row per player per game.
    rows = build_rows(report)
    # The fingerprint of the PDF is stored, so any row can be traced to the exact file.
    digest = hashlib.sha256(report_file.path.read_bytes()).hexdigest()
    # Load: replaces the whole day in one transaction.
    load_day(conn, day, report_file.url, digest, rows, report.not_submitted)
    return len(rows)


# Go through every day, keep count, and print one line for each.
def load(conn, days, folder, session, out=print):
    """Load each day. A bad day is reported and skipped, and the rest carry on."""
    total, missing, failed = 0, [], []
    # Try each day on its own, so one bad PDF does not stop the rest.
    for day in days:
        try:
            count = process_day(conn, day, folder, session)
        # Nothing was saved for this day, so the next run tries it again.
        except (FetchError, ParseError, ValueError, psycopg.Error) as error:
            failed.append(day)
            out(f"{day}  FAILED  {error}")
            continue
        # Count the day, either as having no report or as loaded.
        if count is None:
            missing.append(day)
            out(f"{day}  no report")
        else:
            total += count
            out(f"{day}  {count} rows")
    # The summary at the end of the run.
    out(f"\n{total} rows from {len(days) - len(missing) - len(failed)} days. "
        f"{len(missing)} days had no report. {len(failed)} days failed.")
    return failed


# --- 2. baseline games ---
# Download and save each season's schedule.
def refresh_games(conn, seasons, session, out=print):
    """Load each season's schedule. A bad season keeps what was there, and the rest carry on."""
    failed = []
    for season in seasons:
        try:
            # Download the season, then replace what was stored for it.
            games = fetch_schedule(season, session)
            load_games(conn, season, games)
        except (FetchError, ValueError, psycopg.Error) as error:
            failed.append(season)
            out(f"{season}  FAILED  {error}")
            continue
        # Count the Cup and postponed games for the printed line.
        cup = sum(game.game_type == "NBA Cup" for game in games)
        postponed = sum(game.status == "Postponed" for game in games)
        out(f"{season}  {len(games)} games, {cup} in the NBA Cup, {postponed} postponed")
    return failed


# --- 3. baseline ids ---
# Match names to player IDs, then group rows into injuries.
def refresh_ids(conn, session, out=print):
    """Give every row its player and injury IDs. Return True if every player was found."""
    # Rosters are only needed for the seasons that are loaded.
    seasons = [row[0] for row in conn.execute("SELECT DISTINCT season FROM injury_report")]
    if not seasons:
        raise ValueError("no reports are loaded, so run baseline load first")
    # players.py knows the names, db.assign_ids reads the rows and writes the IDs.
    unknown = assign_ids(conn, fetch_players(seasons, session))
    # Print how many there are now, and any name that needs adding by hand.
    players, injuries = conn.execute(
        "SELECT (SELECT count(*) FROM player), (SELECT count(*) FROM injury)").fetchone()
    out(f"{players} players, {injuries} injuries")
    if unknown:
        out(f"No player ID for: {', '.join(unknown)}. Add them to ALIASES in players.py.")
    return not unknown


# --- 4. baseline players ---
# Look up the details of every player in the player table.
def refresh_players(conn, session, out=print):
    """Fill in every player's birth date, size, position, college, draft pick and experience."""
    # The players to look up are the ones baseline ids found.
    player_ids = [row[0] for row in conn.execute("SELECT player_id FROM player")]
    if not player_ids:
        raise ValueError("there are no players yet, so run baseline ids first")
    # The latest season decides which rosters are "this season" for in_nba.
    last_season = conn.execute("SELECT max(season) FROM injury_report").fetchone()[0]
    # Download the details, then save them.
    details = fetch_details(player_ids, last_season, session)
    save_details(conn, details)
    out(f"{len(details)} players")
    for name in ("in_nba", "undrafted"):
        out(f"  {name:<14} {sum(getattr(found, name) for found in details.values())} are true")
    # Show the gaps, so a source that stops publishing a field is noticed.
    for name in (field.name for field in fields(Details) if field.type is str):
        missing = sum(getattr(found, name) == NA for found in details.values())
        out(f"  {name:<14} {missing} are NA")
    return True


# --- 5. baseline check ---
# Run every check in check.py and print ok or FAIL.
def show_checks(conn, out=print):
    """Print each check. Return True if all of them passed."""
    passed = True
    for name, problems in run_checks(conn):
        # A check passes when it finds no problems.
        out(f"{'FAIL' if problems else 'ok  '}  {name}")
        # A few examples are enough to start looking.
        for problem in problems[:5]:
            out(f"      {problem}")
        if len(problems) > 5:
            out(f"      and {len(problems) - 5} more")
        passed = passed and not problems
    return passed


# --- The start of every command ---
# pyproject.toml points `baseline` here. It reads what was typed, connects to the database, and
# calls the function for that command.
def main(argv=None):
    parser = argparse.ArgumentParser(prog="baseline")
    commands = parser.add_subparsers(dest="command", required=True)
    # The commands and the options each one takes.
    command = commands.add_parser("load", help="load injury reports into Postgres")
    command.add_argument("--season", choices=[*SEASONS, "all"], default="all")
    command.add_argument("--phase", choices=PHASES, default="regular")
    command.add_argument("--from", dest="start", type=date.fromisoformat, help="first day")
    command.add_argument("--to", dest="end", type=date.fromisoformat, help="last day")
    command.add_argument("--reload", action="store_true", help="load days that are already loaded")
    command.add_argument("--pdfs", type=Path, default=Path("data/pdfs"), help="where PDFs are kept")
    games = commands.add_parser("games", help="load the schedule, with NBA Cup and postponed games")
    games.add_argument("--season", choices=[*SEASONS, "all"], default="all")
    commands.add_parser("ids", help="add player and injury IDs to every row")
    commands.add_parser("players", help="add birth date, size, college and draft pick to players")
    commands.add_parser("check", help="check the loaded data for problems")
    args = parser.parse_args(argv)

    # The database address comes from .env, so it is never in the code.
    load_dotenv(find_dotenv(usecwd=True))
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        sys.exit("DATABASE_URL is not set. Copy .env.example to .env first.")

    # ids, players and check take no options. Each returns True if all went well. The exit code
    # says so too (0 is good, 1 is not), which lets a scheduler or CI notice a failure.
    actions = {"ids": refresh_ids, "players": refresh_players,
               "check": lambda conn, session: show_checks(conn)}
    # Run ids, players or check: connect, bring the tables up to date, run, then exit.
    if args.command in actions:
        with psycopg.connect(database_url, autocommit=True) as conn, requests.Session() as session:
            migrate(conn)
            try:
                good = actions[args.command](conn, session)
            except (FetchError, ValueError) as error:
                sys.exit(str(error))
        sys.exit(0 if good else 1)

    # The league runs on Eastern time, so "today" does too, wherever this runs.
    today = datetime.now(ZoneInfo("America/New_York")).date()
    # Run games. Like load, it can take one season or all of them.
    seasons = SEASONS if args.season == "all" else [args.season]
    if args.command == "games":
        with psycopg.connect(database_url, autocommit=True) as conn, requests.Session() as session:
            migrate(conn)
            sys.exit(1 if refresh_games(conn, seasons, session) else 0)

    # What is left is baseline load. Work out which days to load: the season's dates, narrowed by
    # --from and --to.
    days = []
    for season in seasons:
        try:
            # A season without published dates is an error if it was asked for by name, and skipped
            # if not.
            start, end = phase_dates(season, args.phase)
        except ValueError as error:
            if args.season != "all":
                sys.exit(str(error))
            print(f"Skipping {season}: {error}")
            continue
        # Keep the part of the season that is inside --from and --to.
        days += days_to_load(max(start, args.start or start), min(end, args.end or end), today)

    with psycopg.connect(database_url, autocommit=True) as conn, requests.Session() as session:
        migrate(conn)
        # Skip the days that are already in the database.
        if not args.reload:
            done = loaded_days(conn)
            days = [day for day in days if day not in done]
        # Load what is left. The exit code is 1 if any day failed.
        failed = load(conn, days, args.pdfs, session)
    if failed:
        sys.exit(1)
