-- One row is one player for one game, as listed in the last report of the game's day.
-- Missing values are the text 'NA', never NULL or blank.
CREATE TABLE IF NOT EXISTS injury_report (
    season    text NOT NULL,
    game_date date NOT NULL,
    game_time text NOT NULL CHECK (game_time <> ''),
    matchup   text NOT NULL CHECK (matchup ~ '^[A-Z]{3}@[A-Z]{3}$'),
    team      text NOT NULL CHECK (team ~ '^[A-Z]{3}$'),
    player    text NOT NULL CHECK (player <> ''),
    status    text NOT NULL
        CHECK (status IN ('Out', 'Doubtful', 'Questionable', 'Probable', 'Available', 'NA')),
    reason    text NOT NULL CHECK (reason <> ''),
    body_area text NOT NULL CHECK (body_area <> ''),
    severity  text NOT NULL CHECK (severity <> ''),
    PRIMARY KEY (game_date, matchup, team, player)
);
CREATE INDEX IF NOT EXISTS injury_report_season_team ON injury_report (season, team);

-- Bookkeeping, kept apart from the data: which PDF each day came from.
CREATE TABLE IF NOT EXISTS source_report (
    report_date date PRIMARY KEY,
    url         text NOT NULL,
    sha256      text NOT NULL,
    row_count   integer NOT NULL,
    loaded_at   timestamptz NOT NULL DEFAULT now()
);

-- Teams with no rows because they had not filed, so a gap is not mistaken for a healthy team.
CREATE TABLE IF NOT EXISTS team_not_submitted (
    game_date date NOT NULL,
    matchup   text NOT NULL,
    team      text NOT NULL,
    PRIMARY KEY (game_date, matchup, team)
);
