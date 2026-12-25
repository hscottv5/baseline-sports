-- One row is one team that had not filed its report for one game.
select
    game_date,
    matchup,
    team
from {{ source('baseline', 'team_not_submitted') }}
