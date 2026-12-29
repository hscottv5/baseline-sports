-- One row is one number of weeks in one regular season, with the injuries that came back that many
-- weeks after they were last listed. Only the ones that cost a game that season are here, so they
-- add up to recurrent_injuries in league_season_injuries.
with gaps as (
    select
        injury_id,
        is_recurrent,
        -- The same injury is the first one and every one that points to it. lag finds the time
        -- before this one.
        first_date - lag(last_date) over (
            partition by coalesce(injury_parent_id, injury_id)
            order by first_date
        ) as days
    from {{ ref('fct_injuries') }}
),

lost as (
    select distinct season, injury_id
    from {{ ref('fct_player_games') }}
    where is_regular_season
        and is_lost_to_injury
)

select
    lost.season,
    -- Days 1 to 7 are week 1.
    ceil(gaps.days / 7.0)::integer as weeks_later,
    count(*) as recurrent_injuries
from lost
inner join gaps on gaps.injury_id = lost.injury_id
where gaps.is_recurrent
group by 1, 2
