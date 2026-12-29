-- One row is one month of one regular season, for the whole league.
with games as (
    select season, date_trunc('month', game_date)::date as month, count(*) as team_games
    from {{ ref('int_team_games') }}
    where is_regular_season
    group by 1, 2
),

lost as (
    select season, date_trunc('month', game_date)::date as month, count(*) as games_lost_to_injury
    from {{ ref('fct_player_games') }}
    where is_regular_season
        and is_lost_to_injury
    group by 1, 2
)

select
    games.season,
    games.month,
    games.team_games,
    coalesce(lost.games_lost_to_injury, 0) as games_lost_to_injury,
    -- Per team game, because October and April have far fewer games than the other months.
    round(coalesce(lost.games_lost_to_injury, 0)::numeric / games.team_games, 2)
        as injury_games_lost_per_team_game
from games
left join lost
    on lost.season = games.season
    and lost.month = games.month
