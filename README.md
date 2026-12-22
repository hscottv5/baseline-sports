# Baseline Sports

NBA injury history since 2021-22, with every injury taken from the league's official injury
report PDFs and stored in Postgres. An API and a web app showing league trends come next.

![Workflow: NBA injury reports and the game schedule load into Postgres, which will feed an API and a web app](docs/workflow.png)

## Run it

You need Python 3.11+ and Postgres. `docker compose up -d --wait` starts one on port 55432. To use
your own instead, create an empty database and put its address in `.env`.

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
docker compose up -d --wait

baseline load --season 2025-26 --from 2026-03-16 --to 2026-03-20   # a quick first try
baseline load                                                      # every regular season
baseline games                                                     # NBA Cup, postponed games
baseline ids                                                       # player and injury IDs
baseline players                                                   # birth date, size, draft pick
baseline check                                                     # look for problems
baseline load --season 2025-26 --phase playoffs
```

Run `baseline load` again at any time. It picks up new days and any day that failed, and skips the
rest. `--reload` rebuilds days from the PDFs saved in `data/pdfs`. `baseline games` replaces the
schedule each time, so run it after a load to pick up new results and postponements. Then run
`baseline ids`, which works out every ID again, `baseline players` and `baseline check`.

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
| reason | Injury/Illness |
| body_area | Left Calf |
| severity | Strain |
| player_id | 1630191, the NBA's own ID |
| injury_id | 1630191-20260315, or NA if the reason is not an injury |
| occurrence_id | 2026-03-15, the first date the injury was on a report that season |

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

`injury` has one row per injury: `body_part`, `first_date`,
`last_date` and `games_listed`.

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
| drafted_team | SEA, the team that made the pick, before any trade. Undrafted if nobody did |
| pick_number | 2, counted from the first pick of the draft |
| experience | 19, the NBA seasons before the latest one the player was on a roster |

Height, weight and position are from that latest roster too. Some players, mostly on short
contracts, are on none of the rosters, so those columns are `NA` for them.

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

- **The All-Star game is left out.** Play-in games are in `game`, but their injury
  reports are not loaded yet.
- **Body areas are as printed**, so `Low Back`, `Lower Back` and `Back` are separate values. Use
  `body_part` in `injury` to count them together.
- **Count players by `player_id`.** Some names are spelled two ways, such as AJ Green and A.J. Green.

## How it works

| Step | File | Job |
|---|---|---|
| Fetch | `fetch.py` | Gets the day's last report. Server trouble stops the day, so an earlier report is never used by mistake |
| Parse | `parse.py` | Cuts rows on the table's ruled lines, which keeps wrapped reasons with the right player |
| Transform | `transform.py` | Splits the reason, fills `NA`, keeps only that day's games |
| Schedule | `schedule.py` | Labels NBA Cup, play-in and postponed games |
| Players | `players.py` | Matches each name to the NBA's player ID |
| Details | `details.py` | Finds birth date, size, position, college and draft pick |
| Injuries | `injuries.py` | Follows each injury from start to finish |
| Check | `check.py` | Looks for missing days, blanks, unknown games and wrong IDs |
| Load | `db.py` | Replaces one day at a time, all or nothing |

A page that does not look as expected fails that day with a message, and the other days carry on.

## Test it

```bash
docker compose exec db createdb -U baseline baseline_test    # once
export TEST_DATABASE_URL=postgresql://baseline:baseline@localhost:55432/baseline_test
ruff check . && pytest
```

The tests draw their own PDFs with made-up players. The database tests drop tables, so they refuse
any database whose name does not end in `_test`.

This project is not affiliated with the NBA. Injury data: NBA.com injury
reports. Schedule, roster and draft data: SportsDataverse (sportsdataverse.org), CC BY 4.0, reshaped here.
