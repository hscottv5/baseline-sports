-- One row is one team in one regular season, with the games its players lost.
-- Two players out of the same game are two games lost.
with team_games as (
    select season, team, count(*) as team_games
    from {{ ref('int_team_games') }}
    where is_regular_season
    group by season, team
),

games_lost as (
    select
        player_games.season,
        player_games.team,
        count(*) filter (where player_games.is_lost_to_injury) as games_lost_to_injury,
        count(*) filter (where player_games.is_lost_to_illness) as games_lost_to_illness,
        -- Injuries that cost this team at least one game. If the player was traded while hurt, the
        -- injury can count for both teams.
        count(distinct player_games.injury_id) filter (
            where player_games.is_lost_to_injury and not injuries.is_recurrent) as new_injuries,
        count(distinct player_games.injury_id) filter (
            where player_games.is_lost_to_injury and injuries.is_recurrent) as recurrent_injuries
    from {{ ref('fct_player_games') }} as player_games
    left join {{ ref('fct_injuries') }} as injuries
        on injuries.injury_id = player_games.injury_id
    where player_games.is_regular_season
    group by player_games.season, player_games.team
),

-- Starts from the games, so a team that lost nobody still has a row, with zeros.
totals as (
    select
        team_games.season,
        team_games.team,
        team_games.team_games,
        coalesce(games_lost.games_lost_to_injury, 0) as games_lost_to_injury,
        coalesce(games_lost.games_lost_to_illness, 0) as games_lost_to_illness,
        coalesce(games_lost.new_injuries, 0) as new_injuries,
        coalesce(games_lost.recurrent_injuries, 0) as recurrent_injuries
    from team_games
    left join games_lost
        on games_lost.season = team_games.season
        and games_lost.team = team_games.team
)

select
    season,
    team,
    team_games,
    new_injuries,
    recurrent_injuries,
    games_lost_to_injury,
    games_lost_to_illness,
    -- Per team game, so a season in progress can be compared with a full one.
    round(games_lost_to_injury::numeric / team_games, 2) as injury_games_lost_per_team_game,
    round(games_lost_to_illness::numeric / team_games, 2) as illness_games_lost_per_team_game
from totals
