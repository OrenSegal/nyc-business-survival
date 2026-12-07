{#-
  Databricks only. Applies the plan in docs/governance.md to the built tables:
    1. tags every column documented with meta.pii as a Unity Catalog column tag,
    2. masks phone and name columns in staging for anyone outside the steward group,
    3. grants the analyst group read on marts only.
  Run after `dbt build --target databricks`:
    dbt run-operation apply_governance --target databricks --args '{analysts: nyc_survival_readers, stewards: nyc_survival_stewards}'
  Not yet run against a workspace.
-#}
{% macro apply_governance(analysts='nyc_survival_readers', stewards='nyc_survival_stewards') %}
  {% if target.type != 'databricks' %}
    {{ exceptions.raise_compiler_error("apply_governance is for the databricks target") }}
  {% endif %}
  {% set mask_fn = target.catalog ~ '.' ~ target.schema ~ '_staging.mask_pii' %}
  {% set stmts = [
      "create function if not exists " ~ mask_fn ~ "(v string) returns string return case when is_account_group_member('" ~ stewards ~ "') then v else '***' end"
  ] %}
  {% for node in graph.nodes.values() if node.resource_type == 'model' %}
    {% set rel = target.catalog ~ '.' ~ node.schema ~ '.' ~ node.alias %}
    {% for col in node.columns.values() if col.meta.get('pii') %}
      {% do stmts.append("alter table " ~ rel ~ " alter column " ~ col.name ~ " set tags ('pii' = '" ~ col.meta.get('pii_kind', 'yes') ~ "')") %}
      {% if col.meta.get('pii_kind') in ['phone', 'name', 'address'] %}
        {% do stmts.append("alter table " ~ rel ~ " alter column " ~ col.name ~ " set mask " ~ mask_fn) %}
      {% endif %}
    {% endfor %}
  {% endfor %}
  {% do stmts.append("grant use schema, select on schema " ~ target.catalog ~ "." ~ target.schema ~ "_marts to `" ~ analysts ~ "`") %}
  {% for s in stmts %}
    {% do log(s, info=true) %}
    {% do run_query(s) %}
  {% endfor %}
{% endmacro %}
