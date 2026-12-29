-- The league, body part and weeks tables count the same injuries, so they must add up to the same.
with by_body_part as (
    select season, sum(new_injuries) as new_injuries, sum(recurrent_injuries) as recurrent_injuries
    from {{ ref('body_part_season_injuries') }}
    group by season
),

by_week as (
    select season, sum(recurrent_injuries) as recurrent_injuries
    from {{ ref('recurrence_gaps') }}
    group by season
)

select
    season,
    league.new_injuries,
    by_body_part.new_injuries as body_part_new,
    league.recurrent_injuries,
    by_body_part.recurrent_injuries as body_part_recurrent,
    by_week.recurrent_injuries as week_recurrent
from {{ ref('league_season_injuries') }} as league
full join by_body_part using (season)
full join by_week using (season)
where coalesce(league.new_injuries, 0) <> coalesce(by_body_part.new_injuries, 0)
    or coalesce(league.recurrent_injuries, 0) <> coalesce(by_body_part.recurrent_injuries, 0)
    or coalesce(league.recurrent_injuries, 0) <> coalesce(by_week.recurrent_injuries, 0)
    or league.injuries <> league.new_injuries + league.recurrent_injuries
