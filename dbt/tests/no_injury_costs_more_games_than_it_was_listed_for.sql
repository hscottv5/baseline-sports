-- A player cannot lose a game that the injury was not on the report for.
select injury_id, games_listed, games_lost_to_injury, games_lost_to_illness
from {{ ref('fct_injuries') }}
where games_lost_to_injury + games_lost_to_illness > games_listed
