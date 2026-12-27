-- One row is one injury from start to finish.
select
    injury_id,
    player_id,
    body_part,
    {{ na_to_null('side') }} as side,
    {{ na_to_null('injury_details') }} as injury_details,
    first_date,
    last_date,
    games_listed,
    recurrent as is_recurrent,
    injury_parent_id
from {{ source('baseline', 'injury') }}
