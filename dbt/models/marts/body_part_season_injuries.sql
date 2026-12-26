-- One row is one body part in one regular season, across the league. Left and right are together.
-- Only games lost to injury are here. team_season_injuries has the ones lost to illness.
with games_lost as (
    select
        player_games.season,
        -- 'Left Lower Leg' becomes 'Lower Leg'.
        regexp_replace(injuries.body_part, '^(Left|Right|Bilateral) ', '') as body_part,
        player_games.injury_id
    from {{ ref('fct_player_games') }} as player_games
    left join {{ ref('fct_injuries') }} as injuries
        on injuries.injury_id = player_games.injury_id
    where player_games.is_regular_season
        and player_games.is_lost_to_injury
)

select
    season,
    -- The loader groups lungs and teeth with illness. The ones here were injuries, so they are
    -- Other, such as a collapsed lung or a broken tooth.
    case body_part when 'Illness' then 'Other' else coalesce(body_part, 'Unspecified') end
        as body_part,
    -- Injuries that cost at least one game. One that runs into a new season counts in both.
    count(distinct injury_id) as injuries,
    count(*) as games_lost_to_injury,
    round(count(*)::numeric / count(distinct injury_id), 1) as games_lost_per_injury
from games_lost
group by 1, 2
