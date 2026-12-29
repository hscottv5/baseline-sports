-- Counts the games lost in each season straight from the loaded tables, without the models in
-- between, and returns a season if any season table has a different total.
with loaded as (
    select
        report.season,
        count(*) filter (where report.reason in ('Injury', 'Concussion Protocol')) as injury,
        count(*) filter (where report.reason = 'Illness') as illness
    from {{ source('baseline', 'injury_report') }} as report
    inner join {{ source('baseline', 'game') }} as game
        on game.game_date = report.game_date
        and game.matchup = report.matchup
    where report.status = 'Out'
        and game.regular_season
        and game.status <> 'Postponed'
        -- A season with no games lost to either has nothing to compare.
        and report.reason in ('Injury', 'Concussion Protocol', 'Illness')
    group by report.season
),

by_team as (
    select season, sum(games_lost_to_injury) as injury, sum(games_lost_to_illness) as illness
    from {{ ref('team_season_injuries') }}
    group by season
),

by_body_part as (
    select season, sum(games_lost_to_injury) as injury
    from {{ ref('body_part_season_injuries') }}
    group by season
),

by_month as (
    select season, sum(games_lost_to_injury) as injury
    from {{ ref('league_month_injuries') }}
    group by season
)

select
    season,
    loaded.injury as loaded_injury,
    by_team.injury as team_injury,
    by_body_part.injury as body_part_injury,
    by_month.injury as month_injury,
    league.games_lost_to_injury as league_injury,
    loaded.illness as loaded_illness,
    by_team.illness as team_illness
from loaded
full join by_team using (season)
full join by_body_part using (season)
full join by_month using (season)
full join {{ ref('league_season_injuries') }} as league using (season)
where coalesce(loaded.injury, 0) <> coalesce(by_team.injury, 0)
    or coalesce(loaded.injury, 0) <> coalesce(by_body_part.injury, 0)
    or coalesce(loaded.injury, 0) <> coalesce(by_month.injury, 0)
    or coalesce(loaded.injury, 0) <> coalesce(league.games_lost_to_injury, 0)
    or coalesce(loaded.illness, 0) <> coalesce(by_team.illness, 0)
