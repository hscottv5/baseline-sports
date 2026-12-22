"""Load report days into Postgres."""

from collections import defaultdict
from pathlib import Path

from .injuries import assign
from .transform import NA

SQL_DIR = Path(__file__).parent / "sql"


def migrate(conn):
    with conn.transaction():
        for path in sorted(SQL_DIR.glob("*.sql")):
            conn.execute(path.read_text())


def loaded_days(conn):
    return {row[0] for row in conn.execute("SELECT report_date FROM source_report")}


def load_day(conn, day, url, sha256, rows, not_submitted):
    """Replace everything stored for one day, all or nothing, so a day can be loaded again."""
    with conn.transaction(), conn.cursor() as cur:
        cur.execute("DELETE FROM injury_report WHERE game_date = %s", (day,))
        cur.execute("DELETE FROM team_not_submitted WHERE game_date = %s", (day,))
        cur.executemany(
            """INSERT INTO injury_report (season, game_date, game_time, matchup, team, player,
                   status, reason, body_area, severity)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
            [row.values() for row in rows],
        )
        cur.executemany(
            "INSERT INTO team_not_submitted VALUES (%s, %s, %s)",
            [item for item in not_submitted if item[0] == day],
        )
        cur.execute(
            """INSERT INTO source_report (report_date, url, sha256, row_count)
               VALUES (%s, %s, %s, %s)
               ON CONFLICT (report_date) DO UPDATE SET url = EXCLUDED.url,
                   sha256 = EXCLUDED.sha256, row_count = EXCLUDED.row_count, loaded_at = now()""",
            (day, url, sha256, len(rows)),
        )


def load_games(conn, season, games):
    """Replace one season's schedule, all or nothing."""
    with conn.transaction(), conn.cursor() as cur:
        cur.execute("DELETE FROM game WHERE season = %s", (season,))
        cur.executemany(
            "INSERT INTO game VALUES (%s, %s, %s, %s, %s, %s, %s)",
            [game.values() for game in games],
        )


def team_days(conn):
    """Dates each team played with a report on file, to count the games a player was not listed."""
    days = defaultdict(list)
    for day, matchup, silent in conn.execute(
            """SELECT g.game_date, g.matchup, array_agg(t.team) FILTER (WHERE t.team IS NOT NULL)
               FROM game g
               JOIN source_report s ON s.report_date = g.game_date
               LEFT JOIN team_not_submitted t USING (game_date, matchup)
               WHERE g.status <> 'Postponed'
               GROUP BY 1, 2 ORDER BY 1"""):
        for team in matchup.split("@"):
            if team not in (silent or []):
                days[team].append(day)
    return days


def assign_ids(conn, directory):
    """Work out every player and injury ID again, all or nothing. Return names with no player ID."""
    days = team_days(conn)
    if not days:
        raise ValueError("no schedule is loaded, so run baseline games first")
    listings, unknown = defaultdict(list), set()
    for season, day, matchup, team, player, *text in conn.execute(
            """SELECT season, game_date, matchup, team, player, reason, body_area, severity
               FROM injury_report"""):
        player_id = directory.find(player, season)
        if player_id is None:
            unknown.add(player)
        else:
            listings[player_id].append(((day, matchup, team, player), (day, team, *text)))

    injuries, updates = [], []
    for player_id, items in listings.items():
        found, ids = assign(player_id, [row for _, row in items], days)
        injuries += found
        updates += [(*key, player_id, *pair) for (key, _), pair in zip(items, ids, strict=True)]

    with conn.transaction(), conn.cursor() as cur:
        cur.execute("DELETE FROM injury")
        cur.execute("DELETE FROM player WHERE player_id <> ALL(%s)", (list(listings),))
        cur.executemany("""INSERT INTO player (player_id, player) VALUES (%s, %s)
                           ON CONFLICT (player_id) DO UPDATE SET player = EXCLUDED.player""",
                        [(player_id, directory.names[player_id]) for player_id in listings])
        cur.executemany("INSERT INTO injury VALUES (%s, %s, %s, %s, %s, %s)",
                        [injury.values() for injury in injuries])
        cur.execute("""CREATE TEMP TABLE new_id (game_date date, matchup text, team text,
                       player text, player_id text, injury_id text, occurrence_id text)
                       ON COMMIT DROP""")
        with cur.copy("COPY new_id FROM STDIN") as copy:
            for update in updates:
                copy.write_row(update)
        cur.execute("ANALYZE new_id")
        cur.execute("""UPDATE injury_report r
                       SET player_id = n.player_id, injury_id = n.injury_id,
                           occurrence_id = n.occurrence_id
                       FROM new_id n
                       WHERE (r.game_date, r.matchup, r.team, r.player)
                           = (n.game_date, n.matchup, n.team, n.player)
                         AND (r.player_id, r.injury_id, r.occurrence_id)
                           <> (n.player_id, n.injury_id, n.occurrence_id)""")
        cur.execute("""UPDATE injury_report SET player_id = %s, injury_id = %s, occurrence_id = %s
                       WHERE player = ANY(%s)""", (NA, NA, NA, sorted(unknown)))
    return sorted(unknown)


def save_details(conn, details):
    """Fill in the player table, all or nothing. details: player ID -> Details."""
    with conn.transaction(), conn.cursor() as cur:
        cur.executemany(
            """UPDATE player SET date_of_birth = %s, height = %s, weight = %s, position = %s,
                   college = %s, drafted_team = %s, pick_number = %s, experience = %s
               WHERE player_id = %s""",
            [(*found.values(), player_id) for player_id, found in details.items()],
        )
