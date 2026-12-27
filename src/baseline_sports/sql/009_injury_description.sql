-- body_part used to hold the side too, as in 'Left Knee'. The side now has its own column, and
-- injury_details describes the whole injury. Postgres can only add a column at the end, so the
-- table is made again to keep the three together. Its rows are kept, but they have no description
-- until `baseline ids` runs.
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM information_schema.columns
                   WHERE table_schema = current_schema AND table_name = 'injury'
                     AND column_name = 'injury_details') THEN
        CREATE TEMP TABLE old_injury ON COMMIT DROP AS SELECT * FROM injury;
        -- CASCADE also drops the dbt view of this table. `dbt build` makes it again.
        DROP TABLE injury CASCADE;
        CREATE TABLE injury (
            injury_id      text PRIMARY KEY,  -- player ID and first date: '1630191-20260315'
            player_id      text NOT NULL REFERENCES player,
            body_part      text NOT NULL  -- the area, without a side: 'Knee', 'Illness'
                CHECK (body_part <> '' AND body_part !~ '^(Left|Right|Bilateral) '),
            side           text NOT NULL CHECK (side IN ('Left', 'Right', 'Bilateral', 'NA')),
            injury_details text NOT NULL CHECK (injury_details <> ''),  -- 'Left ACL Surgery'
            first_date     date NOT NULL,
            last_date      date NOT NULL,
            games_listed   integer NOT NULL CHECK (games_listed > 0),
            CHECK (last_date >= first_date),
            UNIQUE (player_id, first_date)
        );
        INSERT INTO injury
        SELECT injury_id, player_id, regexp_replace(body_part, '^(Left|Right|Bilateral) ', ''),
            coalesce(substring(body_part FROM '^(Left|Right|Bilateral) '), 'NA'), 'NA',
            first_date, last_date, games_listed
        FROM old_injury;
    END IF;
END $$;
