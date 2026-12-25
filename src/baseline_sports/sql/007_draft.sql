-- The rest of the draft facts. A player who was not drafted has undrafted = true, and 'NA' for the
-- year, round, pick and team.
ALTER TABLE player
    ADD COLUMN IF NOT EXISTS draft_year  text NOT NULL DEFAULT 'NA'
        CHECK (draft_year ~ '^(NA|\d{4})$'),
    ADD COLUMN IF NOT EXISTS draft_round text NOT NULL DEFAULT 'NA'
        CHECK (draft_round ~ '^(NA|\d)$'),
    ADD COLUMN IF NOT EXISTS undrafted   boolean NOT NULL DEFAULT false;

-- drafted_team used to say 'Undrafted'. The new column says it now.
UPDATE player SET undrafted = true, drafted_team = 'NA' WHERE drafted_team = 'Undrafted';
