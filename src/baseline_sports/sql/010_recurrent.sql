-- The same injury again in one season is a re-aggravation, not a new injury. The first one is the
-- parent: recurrent is false, and injury_parent_id is a real NULL, not 'NA'. Every later one has
-- recurrent true and the ID of the first. `baseline ids` fills both in.
ALTER TABLE injury
    ADD COLUMN IF NOT EXISTS recurrent        boolean NOT NULL DEFAULT false,
    ADD COLUMN IF NOT EXISTS injury_parent_id text REFERENCES injury
        CHECK (recurrent = (injury_parent_id IS NOT NULL));
