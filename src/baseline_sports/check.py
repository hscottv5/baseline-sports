"""Checks on the loaded data.

Used by `baseline check`. Each check is a name, which says what should be true, and a query that
returns the rows that break it. No rows means it passed. To add a check, add a pair to the list.
"""

# The list of checks. Each one is a name and an SQL query.
CHECKS = [
    # --- Is everything there? ---
    # Is the game table filled in?
    ("the schedule is loaded",
     "SELECT 'run baseline games' WHERE NOT EXISTS (SELECT FROM game)"),
    # source_report remembers how many rows each PDF gave. Are they all still there?
    ("every day holds as many rows as its report did",
     """SELECT s.report_date, s.row_count AS expected, count(r.player) AS found
        FROM source_report s LEFT JOIN injury_report r ON r.game_date = s.report_date
        GROUP BY 1, 2 HAVING s.row_count <> count(r.player) ORDER BY 1"""),
    # Is there a row from a day that was never loaded?
    ("every row comes from a loaded report",
     """SELECT DISTINCT r.game_date FROM injury_report r
        LEFT JOIN source_report s ON s.report_date = r.game_date
        WHERE s.report_date IS NULL ORDER BY 1"""),
    # --- Is each value possible? ---
    # Turn each row into column and value pairs, and look for blanks and stray spaces.
    ("no cell is blank or has spaces around it",
     """SELECT game_date, player, key FROM injury_report r, jsonb_each_text(to_jsonb(r))
        WHERE value IS NULL OR value = '' OR value <> btrim(value) ORDER BY 1, 2"""),
    # Surgery, sprains and the like belong in type. A few common words are enough to notice rows
    # that were loaded before terms.py existed. `baseline load --reload` fixes those.
    ("no surgery, sprain or other type is left in the injury column",
     r"""SELECT DISTINCT injury FROM injury_report
         WHERE injury ~* '\m(surgery|repair|management|recovery|sprain|strain|tear|fracture"""
     r"""|contusion|soreness|tightness)\M' ORDER BY 1"""),
    # The side has its own column. An injury may only name another one, as in 'Hamstring , Left
    # Ankle' with side Right. `baseline load --reload` fixes rows from before there was a side.
    ("no side is left in the injury column",
     r"""SELECT DISTINCT injury, side FROM injury_report
         WHERE injury ~* '\m(left|right|bilateral)\M'
           AND (side = 'NA' OR injury ~* ('\m' || side || '\M')) ORDER BY 1, 2"""),
    # A row keeps Injury/Illness if classify.py knows none of its words. Rest and Family Reasons are
    # neither, so those may. Anything else needs a new keyword, or was loaded before classify.py.
    ("every Injury/Illness row is sorted into Injury or Illness",
     r"""SELECT DISTINCT injury, type FROM injury_report WHERE reason = 'Injury/Illness'
         AND type !~* '^(rest|(family|personal) reasons)$' ORDER BY 1, 2"""),
    # Is there a row for a game that the schedule does not have?
    ("every row is for a game on the schedule",
     """SELECT DISTINCT r.game_date, r.matchup FROM injury_report r
        LEFT JOIN game g USING (game_date, matchup) WHERE g.matchup IS NULL ORDER BY 1, 2"""),
    # Is the player's team one of the two in the matchup?
    ("every row's team is one of the two playing",
     """SELECT game_date, matchup, team, player FROM injury_report
        WHERE team <> ALL (string_to_array(matchup, '@')) ORDER BY 1, 2"""),
    # Do the reports and the schedule agree on the season?
    ("every row's season matches the schedule",
     """SELECT r.game_date, r.matchup, r.player, r.season FROM injury_report r
        JOIN game g USING (game_date, matchup) WHERE g.season <> r.season ORDER BY 1, 2"""),
    # Is there a day with games but no report, between the first and last day loaded?
    ("every regular season and play-in game day in the loaded range has a report",
     """SELECT DISTINCT g.game_date FROM game g
        LEFT JOIN source_report s ON s.report_date = g.game_date
        WHERE (g.regular_season OR g.game_type = 'Play-In')
          AND g.status <> 'Postponed' AND s.report_date IS NULL
          AND g.game_date BETWEEN (SELECT min(report_date) FROM source_report)
                              AND (SELECT max(report_date) FROM source_report) ORDER BY 1"""),
    # --- Do the IDs and player details hold up? ---
    # Two teams on one day would mean two people share an ID. A trade that day is fine.
    ("no player is listed for two teams on one day, unless traded that day",
     """SELECT game_date, min(player), string_agg(team, ', ') FROM injury_report
        WHERE player_id <> 'NA' GROUP BY game_date, player_id
        HAVING count(DISTINCT team) > 1 AND NOT bool_or(reason = 'Trade Pending') ORDER BY 1"""),
    # Is there a name that baseline ids could not match?
    ("every row has a player ID",
     """SELECT r.player, count(*) AS rows FROM injury_report r
        LEFT JOIN player p USING (player_id) WHERE p.player_id IS NULL
        GROUP BY 1 ORDER BY 2 DESC"""),
    # Has baseline players run since the last new player? Does every pick number belong to a
    # drafted player?
    ("every player's details are filled in, and only drafted players have a pick",
     """SELECT player_id, player, undrafted, drafted_team, draft_year, draft_round, pick_number
        FROM player
        WHERE undrafted <> (drafted_team = 'NA') OR undrafted <> (draft_year = 'NA')
           OR undrafted <> (draft_round = 'NA') OR undrafted <> (pick_number = 'NA')
        ORDER BY 2"""),
    # Injury reasons must have both IDs, and all other reasons must have neither.
    ("every injury row has an injury ID and an occurrence ID, and no other row does",
     """SELECT game_date, player, reason, injury_id, occurrence_id FROM injury_report
        WHERE player_id <> 'NA'
          AND ((reason IN ('Injury', 'Illness', 'Injury/Illness', 'Concussion Protocol'))
               <> (injury_id <> 'NA')
               OR (injury_id = 'NA') <> (occurrence_id = 'NA')) ORDER BY 1, 2"""),
    # Work out each injury's first date of the season again, and compare.
    ("every occurrence ID is the injury's first date that season",
     """SELECT injury_id, season, min(game_date) AS first_date, min(occurrence_id) AS stored
        FROM injury_report WHERE injury_id <> 'NA' GROUP BY 1, 2
        HAVING min(occurrence_id) <> max(occurrence_id)
            OR min(occurrence_id) <> min(game_date)::text ORDER BY 1"""),
    # Work out each injury's dates and number of games again, and compare. FULL JOIN also finds
    # injuries that are in only one of the two places.
    ("the injury table agrees with the rows",
     """SELECT injury_id FROM injury i
        FULL JOIN (SELECT true AS listed, injury_id, player_id, min(game_date) AS first_date,
                          max(game_date) AS last_date, count(*) AS games_listed
                   FROM injury_report WHERE injury_id <> 'NA' GROUP BY injury_id, player_id) r
            USING (injury_id, player_id, first_date, last_date, games_listed)
        WHERE i.body_part IS NULL OR r.listed IS NULL ORDER BY 1"""),
    # The description is picked from the listings, so it is only NA if none of them had one. An
    # injury table from before it had descriptions fails this until `baseline ids` runs.
    ("every injury has a description, if a report gave one",
     """SELECT injury_id FROM injury i WHERE injury_details = 'NA' AND EXISTS (
            SELECT FROM injury_report r
            WHERE r.injury_id = i.injury_id AND r.injury_details <> 'NA') ORDER BY 1"""),
    # Find the first injury to each body part and side in a season again, and compare. An injury's
    # season is the one of its first listing.
    ("every recurrent injury is linked to the first one like it that season",
     """SELECT injury_id, injury_parent_id, first_id FROM (
            SELECT i.injury_id, i.body_part, i.injury_parent_id,
                   first_value(i.injury_id) OVER (
                       PARTITION BY i.player_id, i.body_part, i.side, r.season
                       ORDER BY i.first_date) AS first_id
            FROM injury i JOIN (SELECT DISTINCT injury_id, game_date, season FROM injury_report) r
                ON r.injury_id = i.injury_id AND r.game_date = i.first_date) linked
        WHERE injury_parent_id IS DISTINCT FROM CASE
            WHEN body_part NOT IN ('Illness', 'Unspecified') THEN nullif(first_id, injury_id) END
        ORDER BY 1"""),
]


# Run every query. This is the function `baseline check` calls.
def run_checks(conn):
    """Return (name, problems) for each check, with each problem as one line of text."""
    return [(name, ["  ".join(map(str, row)) for row in conn.execute(query)])
            for name, query in CHECKS]
