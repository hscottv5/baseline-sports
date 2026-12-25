-- One row is one scheduled game. A postponed game keeps its row, and its makeup date has another.
select
    season,
    game_date,
    matchup,
    split_part(matchup, '@', 1) as away_team,
    split_part(matchup, '@', 2) as home_team,
    game_type,
    {{ na_to_null('round') }} as round,
    {{ na_to_null('status') }} as game_status,
    regular_season as is_regular_season
from {{ source('baseline', 'game') }}
