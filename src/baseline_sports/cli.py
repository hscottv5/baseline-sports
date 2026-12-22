"""Command line: load the reports, load the schedule, add IDs, and check the result."""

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


def days_to_load(start, end, today):
    """Finished days only: until midnight Eastern a day's last report is not out yet."""
    end = min(end, today - timedelta(days=1))
    return [start + timedelta(days=n) for n in range((end - start).days + 1)]


def process_day(conn, day, folder, session):
    """Fetch, read and load one day. Return the number of rows, or None if there was no report."""
    report_file = fetch_last_report(day, folder, session)
    if report_file is None:
        return None
    report = parse_report(report_file.path)
    if report.report_date != day:
        raise ParseError(f"the file for {day} says it is for {report.report_date}")
    rows = build_rows(report)
    digest = hashlib.sha256(report_file.path.read_bytes()).hexdigest()
    load_day(conn, day, report_file.url, digest, rows, report.not_submitted)
    return len(rows)


def load(conn, days, folder, session, out=print):
    """Load each day. A bad day is reported and skipped, and the rest carry on."""
    total, missing, failed = 0, [], []
    for day in days:
        try:
            count = process_day(conn, day, folder, session)
        except (FetchError, ParseError, ValueError, psycopg.Error) as error:
            failed.append(day)
            out(f"{day}  FAILED  {error}")
            continue
        if count is None:
            missing.append(day)
            out(f"{day}  no report")
        else:
            total += count
            out(f"{day}  {count} rows")
    out(f"\n{total} rows from {len(days) - len(missing) - len(failed)} days. "
        f"{len(missing)} days had no report. {len(failed)} days failed.")
    return failed


def refresh_games(conn, seasons, session, out=print):
    """Load each season's schedule. A bad season keeps what was there, and the rest carry on."""
    failed = []
    for season in seasons:
        try:
            games = fetch_schedule(season, session)
            load_games(conn, season, games)
        except (FetchError, ValueError, psycopg.Error) as error:
            failed.append(season)
            out(f"{season}  FAILED  {error}")
            continue
        cup = sum(game.game_type == "NBA Cup" for game in games)
        postponed = sum(game.status == "Postponed" for game in games)
        out(f"{season}  {len(games)} games, {cup} in the NBA Cup, {postponed} postponed")
    return failed


def refresh_ids(conn, session, out=print):
    """Give every row its player and injury IDs. Return True if every player was found."""
    seasons = [row[0] for row in conn.execute("SELECT DISTINCT season FROM injury_report")]
    if not seasons:
        raise ValueError("no reports are loaded, so run baseline load first")
    unknown = assign_ids(conn, fetch_players(seasons, session))
    players, injuries = conn.execute(
        "SELECT (SELECT count(*) FROM player), (SELECT count(*) FROM injury)").fetchone()
    out(f"{players} players, {injuries} injuries")
    if unknown:
        out(f"No player ID for: {', '.join(unknown)}. Add them to ALIASES in players.py.")
    return not unknown


def refresh_players(conn, session, out=print):
    """Fill in every player's birth date, size, position, college, draft pick and experience."""
    player_ids = [row[0] for row in conn.execute("SELECT player_id FROM player")]
    if not player_ids:
        raise ValueError("there are no players yet, so run baseline ids first")
    last_season = conn.execute("SELECT max(season) FROM injury_report").fetchone()[0]
    details = fetch_details(player_ids, last_season, session)
    save_details(conn, details)
    out(f"{len(details)} players")
    for number, name in enumerate(field.name for field in fields(Details)):
        missing = sum(found.values()[number] == NA for found in details.values())
        out(f"  {name:<14} {missing} are NA")
    return True


def show_checks(conn, out=print):
    """Print each check. Return True if all of them passed."""
    passed = True
    for name, problems in run_checks(conn):
        out(f"{'FAIL' if problems else 'ok  '}  {name}")
        for problem in problems[:5]:
            out(f"      {problem}")
        if len(problems) > 5:
            out(f"      and {len(problems) - 5} more")
        passed = passed and not problems
    return passed


def main(argv=None):
    parser = argparse.ArgumentParser(prog="baseline")
    commands = parser.add_subparsers(dest="command", required=True)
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

    load_dotenv(find_dotenv(usecwd=True))
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        sys.exit("DATABASE_URL is not set. Copy .env.example to .env first.")

    actions = {"ids": refresh_ids, "players": refresh_players,
               "check": lambda conn, session: show_checks(conn)}
    if args.command in actions:
        with psycopg.connect(database_url, autocommit=True) as conn, requests.Session() as session:
            migrate(conn)
            try:
                good = actions[args.command](conn, session)
            except (FetchError, ValueError) as error:
                sys.exit(str(error))
        sys.exit(0 if good else 1)

    today = datetime.now(ZoneInfo("America/New_York")).date()
    seasons = SEASONS if args.season == "all" else [args.season]
    if args.command == "games":
        with psycopg.connect(database_url, autocommit=True) as conn, requests.Session() as session:
            migrate(conn)
            sys.exit(1 if refresh_games(conn, seasons, session) else 0)

    days = []
    for season in seasons:
        try:
            start, end = phase_dates(season, args.phase)
        except ValueError as error:
            if args.season != "all":
                sys.exit(str(error))
            print(f"Skipping {season}: {error}")
            continue
        days += days_to_load(max(start, args.start or start), min(end, args.end or end), today)

    with psycopg.connect(database_url, autocommit=True) as conn, requests.Session() as session:
        migrate(conn)
        if not args.reload:
            done = loaded_days(conn)
            days = [day for day in days if day not in done]
        failed = load(conn, days, args.pdfs, session)
    if failed:
        sys.exit(1)
