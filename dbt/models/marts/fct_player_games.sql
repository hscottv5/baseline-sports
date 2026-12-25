-- One row is one player on one game's report, marked if the game was lost to injury or illness.
with listings as (
    select
        reports.*,
        games.game_type,
        games.is_regular_season,
        -- False for a postponed game, which the reports keep listing.
        games.team is not null as is_counted_game
    from {{ ref('stg_injury_reports') }} as reports
    left join {{ ref('int_team_games') }} as games
        on games.game_date = reports.game_date
        and games.matchup = reports.matchup
        and games.team = reports.team
)

select
    season,
    game_date,
    matchup,
    team,
    player_name,
    player_id,
    injury_id,
    game_type,
    is_regular_season,
    status,
    reason,
    injury,
    injury_type,
    side,
    injury_details,
    is_counted_game,
    -- Every other reason, such as Rest, is neither. A missing status or reason counts as false.
    coalesce(is_counted_game and status = 'Out'
        and reason in ('Injury', 'Concussion Protocol'), false) as is_lost_to_injury,
    coalesce(is_counted_game and status = 'Out' and reason = 'Illness', false) as is_lost_to_illness
from listings
