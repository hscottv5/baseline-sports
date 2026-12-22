-- IDs added to every row by `baseline ids`. They are 'NA' until it has run, and for good where
-- they do not apply: a rest day has a player but no injury.
ALTER TABLE injury_report
    ADD COLUMN IF NOT EXISTS player_id     text NOT NULL DEFAULT 'NA' CHECK (player_id <> ''),
    ADD COLUMN IF NOT EXISTS injury_id     text NOT NULL DEFAULT 'NA' CHECK (injury_id <> ''),
    -- The first date the injury was on a report that season, for that player. YYYY-MM-DD or 'NA'.
    ADD COLUMN IF NOT EXISTS occurrence_id text NOT NULL DEFAULT 'NA'
        CHECK (occurrence_id ~ '^(NA|\d{4}-\d{2}-\d{2})$');
CREATE INDEX IF NOT EXISTS injury_report_player ON injury_report (player_id);
CREATE INDEX IF NOT EXISTS injury_report_injury ON injury_report (injury_id);

-- One row is one player, under the NBA's own player ID, however the reports spell the name.
CREATE TABLE IF NOT EXISTS player (
    player_id text PRIMARY KEY CHECK (player_id ~ '^\d+$'),
    player    text NOT NULL CHECK (player <> '')
);

-- One row is one injury from start to finish. Built from injury_report by `baseline ids`.
CREATE TABLE IF NOT EXISTS injury (
    injury_id    text PRIMARY KEY,  -- player ID and first date: '1630191-20260315'
    player_id    text NOT NULL REFERENCES player,
    body_part    text NOT NULL CHECK (body_part <> ''),  -- 'Left Knee', 'Illness', 'Unspecified'
    first_date   date NOT NULL,
    last_date    date NOT NULL,
    games_listed integer NOT NULL CHECK (games_listed > 0),
    CHECK (last_date >= first_date),
    UNIQUE (player_id, first_date)
);
