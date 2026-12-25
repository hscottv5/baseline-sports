-- The side of the body, which `baseline load` takes out of injury: Left, Right, Bilateral (both), or
-- NA if the report does not give one. Rows that are already loaded need `baseline load --reload`.
ALTER TABLE injury_report ADD COLUMN IF NOT EXISTS side text NOT NULL DEFAULT 'NA'
    CHECK (side IN ('Left', 'Right', 'Bilateral', 'NA'));

-- An early version of this column was worked out by Postgres. This makes it an ordinary one.
ALTER TABLE injury_report ALTER COLUMN side DROP EXPRESSION IF EXISTS;

-- The whole injury in one text: side, injury and type, without the ones that are NA. Postgres keeps
-- it up to date. Two repeats are left out: a side that was read from type, and an injury that
-- type starts with ('Illness' and 'Illness', 'Face' and 'Face Mask').
ALTER TABLE injury_report ADD COLUMN IF NOT EXISTS injury_details text NOT NULL GENERATED ALWAYS AS (
    coalesce(nullif(btrim(
        CASE WHEN side = 'NA' OR (injury = 'NA' AND type ~* ('\m' || side || '\M')) THEN ''
             ELSE side || ' ' END
        || CASE WHEN injury = 'NA' OR starts_with(lower(type), lower(injury)) THEN ''
                ELSE injury || ' ' END
        || CASE WHEN type = 'NA' THEN '' ELSE type END
    ), ''), 'NA')) STORED;
