-- One row is one scheduled game. A postponed game keeps its row, and its makeup date has another.
-- Join to injury_report on (game_date, matchup).
CREATE TABLE IF NOT EXISTS game (
    season         text NOT NULL,
    game_date      date NOT NULL,
    matchup        text NOT NULL CHECK (matchup ~ '^[A-Z]{3}@[A-Z]{3}$'),
    game_type      text NOT NULL
        CHECK (game_type IN ('Regular Season', 'NBA Cup', 'Play-In', 'Playoffs')),
    round          text NOT NULL CHECK (round <> ''),  -- 'Group Play', 'East 1st Round', or 'NA'
    status         text NOT NULL CHECK (status <> ''),  -- 'Final', 'Scheduled', 'Postponed'
    -- True for every NBA Cup game except the championship, as the league counts them.
    regular_season boolean NOT NULL,
    PRIMARY KEY (game_date, matchup)
);
CREATE INDEX IF NOT EXISTS game_season_type ON game (season, game_type);
