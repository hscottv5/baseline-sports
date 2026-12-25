-- One row is one injury from start to finish.
select
    injury_id,
    player_id,
    body_part,
    first_date,
    last_date,
    games_listed
from {{ source('baseline', 'injury') }}
