{# The loaded tables say 'NA' for anything missing. This makes it a real NULL, and changes the type
   if one is given: na_to_null('weight', 'integer'). #}
{% macro na_to_null(column, type=none) -%}
nullif({{ column }}, 'NA'){% if type %}::{{ type }}{% endif %}
{%- endmacro %}
