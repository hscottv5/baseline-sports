-- One row is one regular season for the whole league.
with lost as (
    select player_games.season, player_games.injury_id, injuries.is_recurrent
    from {{ ref('fct_player_games') }} as player_games
    left join {{ ref('fct_injuries') }} as injuries
        on injuries.injury_id = player_games.injury_id
    where player_games.is_regular_season
        and player_games.is_lost_to_injury
),

games as (
    select season, count(*) as team_games
    from {{ ref('int_team_games') }}
    where is_regular_season
    group by season
),

-- Starts from the games, so a season that lost nobody still has a row, with zeros.
totals as (
    select
        games.season,
        games.team_games,
        -- Injuries that cost at least one game, counted once even if the player changed teams.
        count(distinct lost.injury_id) as injuries,
        count(distinct lost.injury_id) filter (where not lost.is_recurrent) as new_injuries,
        count(distinct lost.injury_id) filter (where lost.is_recurrent) as recurrent_injuries,
        count(lost.season) as games_lost_to_injury,
        count(lost.season) filter (where not lost.is_recurrent) as games_lost_to_new_injuries,
        count(lost.season) filter (where lost.is_recurrent) as games_lost_to_recurrent_injuries
    from games
    left join lost on lost.season = games.season
    group by games.season, games.team_games
)

select
    season,
    team_games,
    injuries,
    new_injuries,
    recurrent_injuries,
    -- nullif gives NULL and not an error when there is nothing to divide by.
    round(100.0 * recurrent_injuries / nullif(injuries, 0), 1) as recurrent_injury_percent,
    games_lost_to_injury,
    games_lost_to_new_injuries,
    games_lost_to_recurrent_injuries,
    round(games_lost_to_injury::numeric / team_games, 2) as injury_games_lost_per_team_game,
    round(games_lost_to_new_injuries::numeric / nullif(new_injuries, 0), 1)
        as games_lost_per_new_injury,
    round(games_lost_to_recurrent_injuries::numeric / nullif(recurrent_injuries, 0), 1)
        as games_lost_per_recurrent_injury
from totals
