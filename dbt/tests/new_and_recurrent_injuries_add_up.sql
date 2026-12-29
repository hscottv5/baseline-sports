-- Every injury is either new or a re-aggravation, so the two must add up to all of them.
select season, body_part, injuries, new_injuries, recurrent_injuries
from {{ ref('body_part_season_injuries') }}
where new_injuries + recurrent_injuries <> injuries
