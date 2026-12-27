"""Everything that is saved to Postgres.

Every command that writes does it here, in one transaction: if anything fails, the database keeps
what it had.

- baseline load: load_day
- baseline games: load_games
- baseline ids: team_days and assign_ids
- baseline players: save_details
"""

from collections import defaultdict
from pathlib import Path

from .injuries import assign
from .transform import NA

# The files that create the tables, next to this one.
SQL_DIR = Path(__file__).parent / "sql"


# Create or update the tables. Called at the start of every command.
def migrate(conn):
    """Create the tables, or bring older ones up to date.

    Every command starts with this. The files run in order each time, and are written so that
    running them again changes nothing.
    """
    with conn.transaction():
        for path in sorted(SQL_DIR.glob("*.sql")):
            conn.execute(path.read_text())


# Look up which days are done. Used by `baseline load`.
def loaded_days(conn):
    """Days that `baseline load` can skip."""
    return {row[0] for row in conn.execute("SELECT report_date FROM source_report")}


# Save one day of injury reports. Used by `baseline load`.
def load_day(conn, day, url, sha256, rows, not_submitted):
    """Replace everything stored for one day, all or nothing, so a day can be loaded again."""
    with conn.transaction(), conn.cursor() as cur:
        # Delete and insert, not update, so a player who is gone from a reloaded report goes too.
        cur.execute("DELETE FROM injury_report WHERE game_date = %s", (day,))
        cur.execute("DELETE FROM team_not_submitted WHERE game_date = %s", (day,))
        cur.executemany(
            """INSERT INTO injury_report (season, game_date, game_time, matchup, team, player,
                   status, reason, injury, type, side)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
            [row.values() for row in rows],
        )
        cur.executemany(
            # Only the teams missing from this day's games. The report lists tomorrow's too.
            "INSERT INTO team_not_submitted VALUES (%s, %s, %s)",
            [item for item in not_submitted if item[0] == day],
        )
        cur.execute(
            # Which PDF the day came from. A reloaded day updates its line.
            """INSERT INTO source_report (report_date, url, sha256, row_count)
               VALUES (%s, %s, %s, %s)
               ON CONFLICT (report_date) DO UPDATE SET url = EXCLUDED.url,
                   sha256 = EXCLUDED.sha256, row_count = EXCLUDED.row_count, loaded_at = now()""",
            (day, url, sha256, len(rows)),
        )


# Save one season of games. Used by `baseline games`.
def load_games(conn, season, games):
    """Replace one season's schedule, all or nothing."""
    with conn.transaction(), conn.cursor() as cur:
        # Delete the season and insert it again, so changed and dropped games are right too.
        cur.execute("DELETE FROM game WHERE season = %s", (season,))
        cur.executemany(
            "INSERT INTO game VALUES (%s, %s, %s, %s, %s, %s, %s)",
            [game.values() for game in games],
        )


# List the dates each team played. injuries.py uses it to count games between listings.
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
        # A team that had not filed cannot have left a player off, so the game does not count.
        for team in matchup.split("@"):
            if team not in (silent or []):
                days[team].append(day)
    return days


# Give every row its IDs and rebuild the player and injury tables. Used by `baseline ids`.
def assign_ids(conn, directory):
    """Work out every player and injury ID again, all or nothing. Return names with no player ID."""
    days = team_days(conn)
    # Without the schedule there is no way to count games, so stop here.
    if not days:
        raise ValueError("no schedule is loaded, so run baseline games first")
    # 1. Find each row's player ID, and collect the rows by player. Each item holds the row's key,
    # to find it again, and the text that injuries.py needs.
    listings, unknown = defaultdict(list), set()
    for season, day, matchup, team, player, *text in conn.execute(
            """SELECT season, game_date, matchup, team, player, reason, injury, type, side,
                      injury_details
               FROM injury_report"""):
        # Look the name up. A name with no match is reported at the end.
        player_id = directory.find(player, season)
        if player_id is None:
            unknown.add(player)
        else:
            listings[player_id].append(((day, matchup, team, player), (day, team, *text)))

    # 2. Group each player's rows into injuries.
    injuries, updates = [], []
    for player_id, items in listings.items():
        # injuries.py does the grouping. Keep its injuries, and the new IDs for each row.
        found, ids = assign(player_id, [row for _, row in items], days)
        injuries += found
        updates += [(*key, player_id, *pair) for (key, _), pair in zip(items, ids, strict=True)]

    with conn.transaction(), conn.cursor() as cur:
        # 3. Save. injury is rebuilt. player is updated in place, to keep what `baseline players`
        # filled in.
        cur.execute("DELETE FROM injury")
        cur.execute("DELETE FROM player WHERE player_id <> ALL(%s)", (list(listings),))
        # Add new players, and update the name of existing ones.
        cur.executemany("""INSERT INTO player (player_id, player) VALUES (%s, %s)
                           ON CONFLICT (player_id) DO UPDATE SET player = EXCLUDED.player""",
                        [(player_id, directory.names[player_id]) for player_id in listings])
        cur.executemany("INSERT INTO injury VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                        [injury.values() for injury in injuries])
        # About 70,000 rows need IDs. Copying them to a temporary table and updating once is much
        # faster than one UPDATE per row.
        cur.execute("""CREATE TEMP TABLE new_id (game_date date, matchup text, team text,
                       player text, player_id text, injury_id text, occurrence_id text)
                       ON COMMIT DROP""")
        with cur.copy("COPY new_id FROM STDIN") as copy:
            for update in updates:
                copy.write_row(update)
        cur.execute("ANALYZE new_id")
        # Only rows whose IDs changed are written.
        cur.execute("""UPDATE injury_report r
                       SET player_id = n.player_id, injury_id = n.injury_id,
                           occurrence_id = n.occurrence_id
                       FROM new_id n
                       WHERE (r.game_date, r.matchup, r.team, r.player)
                           = (n.game_date, n.matchup, n.team, n.player)
                         AND (r.player_id, r.injury_id, r.occurrence_id)
                           <> (n.player_id, n.injury_id, n.occurrence_id)""")
        # A name that is no longer matched must not keep an old ID.
        cur.execute("""UPDATE injury_report SET player_id = %s, injury_id = %s, occurrence_id = %s
                       WHERE player = ANY(%s)""", (NA, NA, NA, sorted(unknown)))
    return sorted(unknown)


# Save birth dates, sizes, draft picks and the rest. Used by `baseline players`.
def save_details(conn, details):
    """Fill in the player table, all or nothing. details: player ID -> Details."""
    with conn.transaction(), conn.cursor() as cur:
        cur.executemany(
            """UPDATE player SET date_of_birth = %s, height = %s, weight = %s, position = %s,
                   college = %s, drafted_team = %s, draft_year = %s, draft_round = %s,
                   pick_number = %s, undrafted = %s, experience = %s, in_nba = %s
               WHERE player_id = %s""",
            [(*found.values(), player_id) for player_id, found in details.items()],
        )
