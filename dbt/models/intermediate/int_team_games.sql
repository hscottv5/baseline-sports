-- One row is one team in one game that counts. It leaves out postponed games, days whose report was
-- not loaded, and teams that had not filed, because nobody knows who was out for those.
with games as (
    select * from {{ ref('stg_games') }}
    where game_status is distinct from 'Postponed'
),

teams as (
    select season, game_date, matchup, game_type, is_regular_season,
        away_team as team, home_team as opponent, false as is_home
    from games
    union all
    select season, game_date, matchup, game_type, is_regular_season,
        home_team, away_team, true
    from games
)

select teams.*
from teams
inner join {{ ref('stg_source_reports') }} as reports
    on reports.report_date = teams.game_date
left join {{ ref('stg_teams_not_submitted') }} as silent
    on silent.game_date = teams.game_date
    and silent.matchup = teams.matchup
    and silent.team = teams.team
where silent.team is null
