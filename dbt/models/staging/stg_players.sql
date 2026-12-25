-- One row is one player. Height, weight, position and experience are from the latest roster.
select
    player_id,
    player as player_name,
    {{ na_to_null('date_of_birth', 'date') }} as date_of_birth,
    -- '6-10' is 6 feet 10 inches, so 82.
    split_part({{ na_to_null('height') }}, '-', 1)::integer * 12
        + split_part({{ na_to_null('height') }}, '-', 2)::integer as height_inches,
    {{ na_to_null('weight', 'integer') }} as weight_pounds,
    {{ na_to_null('position') }} as position,
    {{ na_to_null('college') }} as college,
    {{ na_to_null('drafted_team') }} as drafted_team,
    {{ na_to_null('draft_year', 'integer') }} as draft_year,
    {{ na_to_null('draft_round', 'integer') }} as draft_round,
    {{ na_to_null('pick_number', 'integer') }} as pick_number,
    undrafted as is_undrafted,
    {{ na_to_null('experience', 'integer') }} as seasons_of_experience,
    in_nba as is_in_nba
from {{ source('baseline', 'player') }}
