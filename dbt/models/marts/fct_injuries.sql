-- One row is one injury from start to finish, with the games it cost. An illness is a row too.
with games_lost as (
    select
        injury_id,
        count(*) filter (where is_lost_to_injury) as games_lost_to_injury,
        count(*) filter (where is_lost_to_illness) as games_lost_to_illness
    from {{ ref('fct_player_games') }}
    where injury_id is not null
    group by injury_id
)

select
    injuries.injury_id,
    injuries.player_id,
    players.player_name,
    players.position,
    injuries.body_part,
    injuries.side,
    injuries.injury_details,
    injuries.first_date,
    injuries.last_date,
    injuries.games_listed,
    injuries.is_recurrent,
    injuries.injury_parent_id,
    games_lost.games_lost_to_injury,
    games_lost.games_lost_to_illness
from {{ ref('stg_injuries') }} as injuries
left join {{ ref('stg_players') }} as players
    on players.player_id = injuries.player_id
left join games_lost
    on games_lost.injury_id = injuries.injury_id
