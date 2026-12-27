-- A recurrent injury must point to a first one: same player, body part and side, earlier, and not
-- recurrent itself. An injury that is not recurrent must point to nothing.
select injuries.injury_id, injuries.injury_parent_id
from {{ ref('fct_injuries') }} as injuries
left join {{ ref('fct_injuries') }} as parents
    on parents.injury_id = injuries.injury_parent_id
    and parents.player_id = injuries.player_id
    and parents.body_part = injuries.body_part
    and parents.side is not distinct from injuries.side
    and parents.first_date < injuries.first_date
    and not parents.is_recurrent
where injuries.is_recurrent <> (parents.injury_id is not null)
    or injuries.is_recurrent <> (injuries.injury_parent_id is not null)
