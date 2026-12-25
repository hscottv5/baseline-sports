{# Fails if two rows have the same values in all of these columns. dbt's own unique test takes one
   column only. #}
{% test unique_together(model, columns) %}
select {{ columns | join(', ') }}, count(*) as copies
from {{ model }}
group by {{ columns | join(', ') }}
having count(*) > 1
{% endtest %}
