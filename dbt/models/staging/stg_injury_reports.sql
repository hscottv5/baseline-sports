-- One row is one player for one game, as listed in the last report of the game's day.
select
    season,
    game_date,
    {{ na_to_null('game_time') }} as game_time,
    matchup,
    team,
    player as player_name,
    {{ na_to_null('player_id') }} as player_id,
    {{ na_to_null('status') }} as status,
    {{ na_to_null('reason') }} as reason,
    {{ na_to_null('injury') }} as injury,
    {{ na_to_null('type') }} as injury_type,
    {{ na_to_null('side') }} as side,
    {{ na_to_null('injury_details') }} as injury_details,
    {{ na_to_null('injury_id') }} as injury_id,
    -- The first date the injury was on a report that season.
    {{ na_to_null('occurrence_id', 'date') }} as season_first_date
from {{ source('baseline', 'injury_report') }}
