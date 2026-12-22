-- Filled in by `baseline players`. Text, because a value nobody publishes is 'NA' like everywhere
-- else. Height, weight, position and experience are from the player's latest NBA roster.
ALTER TABLE player
    ADD COLUMN IF NOT EXISTS date_of_birth text NOT NULL DEFAULT 'NA'
        CHECK (date_of_birth ~ '^(NA|\d{4}-\d{2}-\d{2})$'),
    ADD COLUMN IF NOT EXISTS height        text NOT NULL DEFAULT 'NA'
        CHECK (height ~ '^(NA|\d-\d{1,2})$'),  -- feet and inches: '6-10'
    ADD COLUMN IF NOT EXISTS weight        text NOT NULL DEFAULT 'NA'
        CHECK (weight ~ '^(NA|\d+)$'),  -- pounds
    ADD COLUMN IF NOT EXISTS position      text NOT NULL DEFAULT 'NA'
        CHECK (position ~ '^(NA|[GFC](-[GFC])?)$'),
    ADD COLUMN IF NOT EXISTS college       text NOT NULL DEFAULT 'NA' CHECK (college <> ''),
    -- The team that made the pick, before any trade, under its code at the time: 'SEA'.
    ADD COLUMN IF NOT EXISTS drafted_team  text NOT NULL DEFAULT 'NA'
        CHECK (drafted_team ~ '^(NA|Undrafted|[A-Z]{3})$'),
    ADD COLUMN IF NOT EXISTS pick_number   text NOT NULL DEFAULT 'NA'
        CHECK (pick_number ~ '^(NA|\d+)$'),  -- counted from the first pick of the draft
    ADD COLUMN IF NOT EXISTS experience    text NOT NULL DEFAULT 'NA'
        CHECK (experience ~ '^(NA|\d+)$');  -- NBA seasons before that roster's, 0 for a rookie
