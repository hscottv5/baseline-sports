-- Count the games lost straight from the loaded tables, without any model, and compare the total.
-- A join that drops or repeats rows on the way makes the two differ.
with loaded as (
    select
        count(*) filter (where r.reason in ('Injury', 'Concussion Protocol')) as to_injury,
        count(*) filter (where r.reason = 'Illness') as to_illness
    from {{ source('baseline', 'injury_report') }} as r
    where r.status = 'Out'
        and exists (
            select from {{ source('baseline', 'game') }} as g
            where g.game_date = r.game_date and g.matchup = r.matchup and g.status <> 'Postponed')
),

built as (
    select
        count(*) filter (where is_lost_to_injury) as to_injury,
        count(*) filter (where is_lost_to_illness) as to_illness
    from {{ ref('fct_player_games') }}
)

select loaded.to_injury, built.to_injury as built_to_injury,
    loaded.to_illness, built.to_illness as built_to_illness
from loaded cross join built
where (loaded.to_injury, loaded.to_illness) <> (built.to_injury, built.to_illness)
