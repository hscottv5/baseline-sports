-- True if the player was on a team's roster or a game roster in the latest season loaded. False
-- does not mean retired: free agents and players in other leagues are false too.
ALTER TABLE player ADD COLUMN IF NOT EXISTS in_nba boolean NOT NULL DEFAULT false;
