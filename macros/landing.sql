{#- The one place the two adapters read raw files differently. -#}
{% macro landing(table) -%}
  {%- if target.type == 'duckdb' -%}
    read_parquet('{{ var("landing_path", "data/landing/nyc_open_data") }}/{{ table }}/*.parquet', union_by_name = true)
  {%- else -%}
    read_files('{{ var("landing_path", "/Volumes/workspace/nyc_raw/landing/nyc_open_data") }}/{{ table }}/', format => 'parquet')
  {%- endif -%}
{%- endmacro %}

{#- Socrata dates arrive as text like 2026-10-27T00:00:00.000; keep the calendar day, no timezone math. -#}
{% macro to_date(col) -%}
  try_cast(substr({{ col }}, 1, 10) as date)
{%- endmacro %}
