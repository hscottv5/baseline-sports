"""Checks on the loaded data. Each query returns the rows that break a rule, so none is good."""

CHECKS = [
    ("the schedule is loaded",
     "SELECT 'run baseline games' WHERE NOT EXISTS (SELECT FROM game)"),
    ("every day holds as many rows as its report did",
     """SELECT s.report_date, s.row_count AS expected, count(r.player) AS found
        FROM source_report s LEFT JOIN injury_report r ON r.game_date = s.report_date
        GROUP BY 1, 2 HAVING s.row_count <> count(r.player) ORDER BY 1"""),
    ("every row comes from a loaded report",
     """SELECT DISTINCT r.game_date FROM injury_report r
        LEFT JOIN source_report s ON s.report_date = r.game_date
        WHERE s.report_date IS NULL ORDER BY 1"""),
    ("no cell is blank or has spaces around it",
     """SELECT game_date, player, key FROM injury_report r, jsonb_each_text(to_jsonb(r))
        WHERE value IS NULL OR value = '' OR value <> btrim(value) ORDER BY 1, 2"""),
    ("every row is for a game on the schedule",
     """SELECT DISTINCT r.game_date, r.matchup FROM injury_report r
        LEFT JOIN game g USING (game_date, matchup) WHERE g.matchup IS NULL ORDER BY 1, 2"""),
    ("every row's team is one of the two playing",
     """SELECT game_date, matchup, team, player FROM injury_report
        WHERE team <> ALL (string_to_array(matchup, '@')) ORDER BY 1, 2"""),
    ("every row's season matches the schedule",
     """SELECT r.game_date, r.matchup, r.player, r.season FROM injury_report r
        JOIN game g USING (game_date, matchup) WHERE g.season <> r.season ORDER BY 1, 2"""),
    ("every regular season game day in the loaded range has a report",
     """SELECT DISTINCT g.game_date FROM game g
        LEFT JOIN source_report s ON s.report_date = g.game_date
        WHERE g.regular_season AND g.status <> 'Postponed' AND s.report_date IS NULL
          AND g.game_date BETWEEN (SELECT min(report_date) FROM source_report)
                              AND (SELECT max(report_date) FROM source_report) ORDER BY 1"""),
    ("no player is listed for two teams on one day, unless traded that day",
     """SELECT game_date, min(player), string_agg(team, ', ') FROM injury_report
        WHERE player_id <> 'NA' GROUP BY game_date, player_id
        HAVING count(DISTINCT team) > 1 AND NOT bool_or(reason = 'Trade Pending') ORDER BY 1"""),
    ("every row has a player ID",
     """SELECT r.player, count(*) AS rows FROM injury_report r
        LEFT JOIN player p USING (player_id) WHERE p.player_id IS NULL
        GROUP BY 1 ORDER BY 2 DESC"""),
    ("every player's details are filled in, and only drafted players have a pick",
     """SELECT player_id, player, drafted_team, pick_number FROM player
        WHERE drafted_team = 'NA' OR (drafted_team = 'Undrafted') <> (pick_number = 'NA')
        ORDER BY 2"""),
    ("every injury row has an injury ID and an occurrence ID, and no other row does",
     """SELECT game_date, player, reason, injury_id, occurrence_id FROM injury_report
        WHERE player_id <> 'NA'
          AND ((reason IN ('Injury/Illness', 'Concussion Protocol')) <> (injury_id <> 'NA')
               OR (injury_id = 'NA') <> (occurrence_id = 'NA')) ORDER BY 1, 2"""),
    ("every occurrence ID is the injury's first date that season",
     """SELECT injury_id, season, min(game_date) AS first_date, min(occurrence_id) AS stored
        FROM injury_report WHERE injury_id <> 'NA' GROUP BY 1, 2
        HAVING min(occurrence_id) <> max(occurrence_id)
            OR min(occurrence_id) <> min(game_date)::text ORDER BY 1"""),
    ("the injury table agrees with the rows",
     """SELECT injury_id FROM injury i
        FULL JOIN (SELECT true AS listed, injury_id, player_id, min(game_date) AS first_date,
                          max(game_date) AS last_date, count(*) AS games_listed
                   FROM injury_report WHERE injury_id <> 'NA' GROUP BY injury_id, player_id) r
            USING (injury_id, player_id, first_date, last_date, games_listed)
        WHERE i.body_part IS NULL OR r.listed IS NULL ORDER BY 1"""),
]


def run_checks(conn):
    """Return (name, problems) for each check, with each problem as one line of text."""
    return [(name, ["  ".join(map(str, row)) for row in conn.execute(query)])
            for name, query in CHECKS]
