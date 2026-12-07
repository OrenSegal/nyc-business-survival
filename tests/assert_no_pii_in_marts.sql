-- Runs after every mart (dbt cannot see refs made inside the loop below).
-- depends_on: {{ ref('dim_business') }}
-- depends_on: {{ ref('dim_date') }}
-- depends_on: {{ ref('dim_industry') }}
-- depends_on: {{ ref('dim_location') }}
-- depends_on: {{ ref('fct_license_spells') }}
-- depends_on: {{ ref('mart_complaint_landmark') }}
-- depends_on: {{ ref('mart_survival_curve') }}
-- depends_on: {{ ref('mart_survival_summary') }}
-- Fails for every mart column whose name matches a column tagged pii in any model's docs.
{% set pii = [] %}
{% for node in graph.nodes.values() if node.resource_type == 'model' %}
  {% for col in node.columns.values() if col.meta.get('pii') %}
    {% do pii.append(col.name | lower) %}
  {% endfor %}
{% endfor %}
{% set violations = [] %}
{% if execute %}
  {% for node in graph.nodes.values() if node.resource_type == 'model' and node.fqn[1] == 'marts' %}
    {% for col in adapter.get_columns_in_relation(adapter.get_relation(node.database, node.schema, node.alias)) if col.name | lower in pii %}
      {% do violations.append((node.name, col.name)) %}
    {% endfor %}
  {% endfor %}
{% endif %}
{% if violations %}
  {% for model, col in violations %}
select '{{ model }}' as model_name, '{{ col }}' as pii_column{% if not loop.last %} union all{% endif %}
  {% endfor %}
{% else %}
select 'none' as model_name, 'none' as pii_column where 1 = 0
{% endif %}
