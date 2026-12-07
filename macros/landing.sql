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

{#- Point-in-polygon, the second adapter difference. Databricks uses its built-in ST functions (not yet run). -#}
{% macro geom_from_geojson(col) -%}
  {%- if target.type == 'duckdb' -%} ST_GeomFromGeoJSON({{ col }})
  {%- else -%} st_geomfromgeojson({{ col }}) {%- endif -%}
{%- endmacro %}

{% macro point_in(geom, lon, lat) -%}
  {%- if target.type == 'duckdb' -%} ST_Contains({{ geom }}, ST_Point({{ lon }}, {{ lat }}))
  {%- else -%} st_contains({{ geom }}, st_point({{ lon }}, {{ lat }})) {%- endif -%}
{%- endmacro %}
