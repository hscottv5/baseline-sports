# Baseline Sports

[![CI](https://github.com/hscottv5/baseline-sports/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/hscottv5/baseline-sports/actions/workflows/ci.yml)

NBA injury history since 2021-22, with every injury taken from the league's official injury
report PDFs and stored in Postgres. dbt turns it into tested tables that answer one question: how many
games does each team lose to injury? An API serves those tables as JSON. A web app showing league trends
comes next.

![Workflow: baseline commands load NBA injury reports, games and players into Postgres, and dbt builds the analytics tables that will feed an API and a web app](docs/workflow.png)

## Set it up

You need Python 3.11+ and Postgres. `docker compose up -d --wait` starts one on port 55432. To use
your own instead, create an empty database and put its address in `.env`.

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
docker compose up -d --wait
```

## Run it

Run the commands in this order, the first time and for every update. Each one builds on the ones
before it.

![Run order: baseline load, then games, ids, players and check, with the tables each one writes](docs/run-order.png)

```bash
baseline load
baseline load --phase play-in
baseline games
baseline ids
baseline players
baseline check
```

1. **`baseline load`** downloads the last official injury report of each regular season day, reads
   its table and saves the rows. It skips days it already has and tries failed days again, so only
   the first run is long. For a quick first try, add
   `--season 2025-26 --from 2026-03-16 --to 2026-03-20`. With `--phase play-in` it loads the few days
   between the regular season and the playoffs.
2. **`baseline games`** replaces the schedule, which picks up new results, NBA Cup games and
   postponements.
3. **`baseline ids`** matches each name to the NBA's player ID and links the rows that belong to one
   injury. It counts team games between listings, so it stops if the schedule is not loaded.
   New rows have `NA` for their IDs until it runs.
4. **`baseline players`** fills in each player's birth date, size, position, college, draft pick,
   experience and `in_nba`. New players have no details until it runs.
5. **`baseline check`** changes no data. It prints `ok` or `FAIL` for each check, with the first few
   problems it found.

All of them are safe to run again. Two more options for `baseline load`:

- `--reload` rebuilds days from the PDFs saved in `data/pdfs`.
- `--season 2025-26 --phase playoffs` loads a season's playoffs.

After either one, run the other four commands again.

### Build the analysis tables with dbt

Once `baseline check` passes, [dbt](https://docs.getdbt.com) builds and tests a second set of tables
in a schema named `analytics`. The loaded tables are not changed.

```bash
pip install -e ".[dbt]"    # once
cd dbt && dbt build
```

![Map of models: six staging views feed int_team_games, fct_player_games and fct_injuries, which feed the five summary tables](docs/models.png)

| Table | One row is |
|---|---|
| `stg_...` | The same as the loaded table, with a real `NULL` for `NA`, and real dates and numbers |
| `int_team_games` | One team in one game that counts: not postponed, and the team filed its report |
| `fct_player_games` | One player on one game's report, marked if the game was lost to injury or illness |
| `fct_injuries` | One injury, with the player, the dates and the games lost |
| `team_season_injuries` | One team in one season, with its injuries and games lost, in total and per team game |
| `body_part_season_injuries` | One body part in one season, with the injuries and the games lost to them |
| `league_season_injuries` | One season, with new injuries and re-aggravations and the games lost to each |
| `league_month_injuries` | One month of one season, with the games lost per team game |
| `recurrence_gaps` | One number of weeks in one season, with the injuries that came back after that long |

A game is lost to injury if the player is `Out` and the reason is `Injury` or `Concussion Protocol`.
Illness is counted separately. Rest, trades and G League are neither.

The five summary tables count the regular season only, which includes every NBA Cup game except the
championship. Two players out of the same game are two games lost. `body_part_season_injuries` puts
left and right together, and counts only the injuries that cost at least one game. Its
`recurrent_injuries` column is how many of those were the same injury again that season, and
`new_injuries` is the rest.

This lists the teams that lost the most in one season:

```sql
SELECT team, team_games, games_lost_to_injury, injury_games_lost_per_team_game
FROM analytics.team_season_injuries
WHERE season = '2025-26'
ORDER BY injury_games_lost_per_team_game DESC;
```

`dbt docs generate && dbt docs serve` opens a page with every column's description, the SQL and a map
you can click through.

dbt connects to the database from `docker-compose.yml`. To use another one, set `PGHOST`, `PGPORT`,
`PGUSER`, `PGPASSWORD` and `PGDATABASE`, because dbt does not read `.env`.

### Run the API

The API returns the tables dbt built as JSON. It only reads, so it cannot change your data. Run
`dbt build` first, then start it from the project folder:

```bash
pip install -e ".[api]"    # once
python -m uvicorn baseline_sports.api:app --reload
```

Open http://localhost:8000/docs to see every endpoint and try it. Press Ctrl+C to stop. It uses the
`DATABASE_URL` in `.env`.

| Endpoint | Returns |
|---|---|
| `/health` | `ok` if the API can reach the database |
| `/seasons` | The seasons you can ask for, newest first |
| `/seasons/2025-26/teams` | Every team's games lost that season, highest injury rate first |
| `/seasons/2025-26/body-parts` | Every body part's injuries, how many were new or came back, and games lost, most games first |
| `/players?search=curry` | Players and their details, by name |
| `/players/201939/injuries` | One player's injuries, newest first |
| `/injuries?is_recurrent=true` | Injuries, newest first. Filters: `body_part`, `is_recurrent`, `date_from`, `date_to` |
| `/games?team=DET` | The schedule, newest first. Filters: `season`, `team`, `game_type`, `date_from`, `date_to` |
| `/player-games?season=2025-26&status=Out` | Every row of the injury reports, newest first. Filters: `season`, `team`, `player_id`, `injury_id`, `status`, `reason`, `date_from`, `date_to` |
| `/report-days` | The NBA report behind each day of data, newest first. Filters: `date_from`, `date_to` |
| `/teams-not-submitted` | Teams that had not sent in their injuries, newest first. Filters: `date_from`, `date_to` |

Long lists, such as `/players`, come one page at a time. `limit` is the page size, 50 unless you ask
for up to 500, and `offset` is how many rows to skip. `total` in the answer counts every match.

A value of the wrong shape, such as the season `2025`, is a 422 error. A season or player that does
not exist is a 404. A list with no matches is empty, which is not an error. If the
database is down or `dbt build` has not been run, it is a 503 with a message that says which.

## The data

![Database schema: injury_report links to player, injury, game and source_report](docs/schema.png)

One row in `injury_report` is one player for one game, as listed in the last report of the game's
day. Anything missing is the text `NA`.

| Column | Example |
|---|---|
| season | 2025-26 |
| game_date | 2026-03-17 |
| game_time | 07:00 (Eastern, as printed) |
| matchup | DET@WAS |
| team | DET |
| player | Isaiah Stewart |
| status | Out |
| reason | Injury, Illness, Rest, G League and so on |
| injury | Calf, what is hurt |
| type | Strain, the kind of injury or the treatment |
| side | Left, Right, Bilateral, or NA if the report does not give one |
| injury_details | Left Calf Strain, the side, injury and type together, without any that are NA |
| player_id | 1630191, the NBA's own ID |
| injury_id | 1630191-20260315, or NA if the reason is not an injury |
| occurrence_id | 2026-03-15, the first date the injury was on a report that season |

The reports are meant to print the body part, a semicolon, then the kind of injury. Many print it all
as the body part, such as `Right ACL Repair / Surgery`. `terms.py` moves words like surgery, repair,
sprain and soreness to `type`, and the side to `side`, so that row has `ACL`, `Repair / Surgery` and
`Right`. Illnesses, concussions and sciatica stay in `injury`, because no other body part is given.

If a report names two sides, `side` is the first one and the other stays in the text:
`Right Hamstring , Left Ankle` has the side `Right` and the injury `Hamstring , Left Ankle`.

### How injury and illness are told apart

The reports print `Injury/Illness` for both. `classify.py` looks for keywords in `injury` and `type`
and changes the reason to `Injury` or `Illness`.

- A row that names both, such as `Left Ankle` and `Sprain/Illness`, is an `Injury`.
- Blood clots and dental work are `Illness`. A collapsed lung is an `Injury`.
- A row with no keyword, such as `Family Reasons`, keeps `Injury/Illness`. `baseline check` lists any
  new wording, so a keyword can be added.
- Other reasons, such as `Concussion Protocol` and `Health and Safety Protocols`, stay as printed.

### How rows become one injury

The reports do not number injuries. `baseline ids` gives rows the same `injury_id` when they are for
the same player and body part, and the player was never off the list for more than 5 team games in
between. The ID is the player ID and the injury's first date.

- Wording can change along the way. `Left Knee` and `Left ACL` are both the left knee.
- An injury that runs into the next season keeps its `injury_id` and gets a new `occurrence_id`.
- Illness and concussion count as injuries. Rest, G League, trades, health and safety protocols and
  personal reasons do not, so their IDs are `NA`.
- When a report names two body parts, the first one counts.

The 5-game limit is a judgement call. It is `MAX_GAP` in `injuries.py`.

`injury` has one row per injury:

| Column | Example |
|---|---|
| injury_id | 1630191-20260315 |
| player_id | 1630191 |
| body_part | Knee, the area without a side. Every wording is grouped into about 20 areas |
| side | Left, Right, Bilateral, or NA if no report gives one |
| injury_details | Left ACL Surgery, the full description |
| first_date | 2026-03-15, the first report that lists it |
| last_date | 2026-04-02, the last report that lists it |
| games_listed | 9, the games it was on the report for |
| recurrent | true if the player already had this injury earlier that season |
| injury_parent_id | 1630191-20251104, the first one that season. Empty (`NULL`) if this is the first |

The reports often change how they describe one injury: `Left Knee Soreness`, then `Left ACL Surgery`,
then `Left Knee Injury Management`. `injury_details` is the description that the most games were
listed under, and the latest one if there is a tie. Wording that does not say what is wrong, such as
`Injury Management`, is used only if there is nothing better. `injury_report` keeps every wording.

A second injury to the same body part and side in one season is a re-aggravation, not a new injury.
The type can differ, because the reports often reword one injury: `Left Knee Soreness`, then
`Left Knee Sprain`.

The first is the parent, and every later one has `recurrent` true and the first one's ID in
`injury_parent_id`.

- An injury belongs to the season it started in, and each season starts again.
- Illness is never recurrent, and neither is an injury whose body part is `Unspecified`.
- A gap of 5 team games or fewer is still the same injury, so it is not a recurrence.

This counts the players with the most re-aggravations:

```sql
SELECT p.player, count(*) AS re_aggravations
FROM injury i JOIN player p USING (player_id)
WHERE i.recurrent
GROUP BY p.player_id, p.player
ORDER BY re_aggravations DESC;
```

### Player details

The `player` table has one row per player ID.

| Column | Example |
|---|---|
| player_id | 201142 |
| player | Kevin Durant |
| date_of_birth | 1988-09-29 |
| height | 6-11 |
| weight | 234 (pounds) |
| position | F |
| college | Texas, or NA if there was none or it is not known |
| drafted_team | SEA, the team that made the pick, before any trade. NA if undrafted |
| draft_year | 2007, or NA if undrafted |
| draft_round | 1, or NA if undrafted |
| pick_number | 2, counted from the first pick of the draft, or NA if undrafted |
| undrafted | true if nobody drafted the player |
| in_nba | true if the player was on a team or game roster in the latest season loaded |
| experience | 19, the NBA seasons before the latest one the player was on a roster |

Height, weight and position are from that latest roster too. Some players, mostly on short
contracts, are on none of the rosters, so those columns are `NA` for them.

`in_nba` being false does not mean a player retired. Free agents and players in other leagues are
false too.

The `game` table has one row per scheduled game. Join it on `game_date` and `matchup`.

| Column | Example |
|---|---|
| season | 2025-26 |
| game_date | 2025-12-16 |
| matchup | NYK@SAS |
| game_type | Regular Season, NBA Cup, Play-In or Playoffs |
| round | Group Play, Quarterfinals, East 1st Round or NA |
| status | Final, Scheduled or Postponed |
| regular_season | true for every NBA Cup game except the championship |

`source_report` records which PDF each day came from. `team_not_submitted` lists teams that had not
filed, so a gap is not mistaken for a healthy team.

## Know before you count

- **Leave out postponed games.** The reports keep listing a game that was called off that day.
- **Group on `game_type` to separate NBA Cup games**, or use `regular_season` to count them the way
  the league does. `game_type` has no NBA Cup before 2023-24, when the Cup began.

```sql
SELECT g.season, g.game_type, i.team, count(*) AS games_missed
FROM injury_report i
JOIN game g USING (game_date, matchup)
WHERE i.status = 'Out' AND g.status <> 'Postponed'
GROUP BY 1, 2, 3
ORDER BY games_missed DESC;
```

- **The All-Star game is left out.** Playoff games are in `game`, but their injury reports are only
  there if you load them with `--phase playoffs`.
- **Play-in games are not in the season totals**, which count the regular season only. They do count
  in the games one injury cost, in `fct_injuries`.
- **Injuries are as printed**, so `Low Back`, `Lower Back` and `Back` are separate values. Use
  `body_part` in `injury` to count them together.
- **Count players by `player_id`.** Some names are spelled two ways, such as AJ Green and A.J. Green.

## How it works

| Step | File | Job |
|---|---|---|
| Fetch | `fetch.py` | Gets the day's last report. Server trouble stops the day, so an earlier report is never used by mistake |
| Parse | `parse.py` | Cuts rows on the table's ruled lines, which keeps wrapped reasons with the right player |
| Sort | `terms.py` | Moves surgery, sprains and the like from `injury` to `type`, and the side to `side` |
| Classify | `classify.py` | Turns `Injury/Illness` into `Injury` or `Illness` by keyword |
| Transform | `transform.py` | Splits the reason, fills `NA`, keeps only that day's games |
| Schedule | `schedule.py` | Labels NBA Cup, play-in and postponed games |
| Players | `players.py` | Matches each name to the NBA's player ID |
| Details | `details.py` | Finds birth date, size, position, college and draft pick |
| Injuries | `injuries.py` | Follows each injury from start to finish |
| Check | `check.py` | Looks for missing days, blanks, unknown games and wrong IDs |
| Load | `db.py` | Replaces one day at a time, all or nothing |
| Serve | `api.py` | Returns the dbt tables as JSON |

A page that does not look as expected fails that day with a message, and the other days carry on.

## Test it

```bash
docker compose exec db createdb -U baseline baseline_test    # once
export TEST_DATABASE_URL=postgresql://baseline:baseline@localhost:55432/baseline_test
ruff check . && pytest
```

The tests draw their own PDFs with made-up players. The database tests drop tables, so they refuse
any database whose name does not end in `_test`. Add `--cov` to see how much of the code they reach.

`test_sample_load.py` runs all five commands on three days of made-up reports, then expects `baseline
check` to pass. A second run has wording nobody has seen before, and expects it to fail.

`test_api.py` calls every endpoint against a few made-up rows, including wrong seasons and a database
that is down. `api_contract.py` asks every endpoint, with every filter, for the real tables dbt
built. Run it after `dbt build` with `pytest tests/api_contract.py`.

`baseline check` asks whether the load worked. `dbt build` asks whether the tables made from it are
right, in three ways:

- **Unit tests** feed a model a few made-up rows, to prove rules such as leaving out a postponed game.
- **Data tests** look for repeated rows, broken links and values that should not exist.
- **Totals** are counted again straight from the loaded tables, and must match the final ones.

GitHub Actions runs ruff and every test on each pull request and each push to `main`, with a real
Postgres, on Python 3.11 and 3.14. It fails if the tests reach less than 90% of the code. Nothing is
downloaded from the NBA.

A separate job loads the same made-up reports into an empty database, then runs `baseline check`,
`dbt build` and `api_contract.py`. dbt gets its own database because the tests above drop the tables its views read.

This project is not affiliated with the NBA. Injury data: NBA.com injury
reports. Schedule, roster and draft data: SportsDataverse (sportsdataverse.org), CC BY 4.0, reshaped here.
