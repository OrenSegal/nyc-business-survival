# Running on Databricks Free Edition

Status: the `databricks` target parses in CI. It has not been run against a workspace yet.
Everything below is the plan for that first run; tick items off and note what differed.

Free Edition limits that shape the plan: one serverless SQL warehouse capped at 2X-Small,
a daily compute quota, and restricted outbound internet. So ingestion stays outside
Databricks, and the warehouse only reads parquet that you upload.

## One time

- [ ] Sign up for Databricks Free Edition and open the workspace.
- [ ] Note the workspace host (`dbc-xxxx.cloud.databricks.com`).
- [ ] SQL Warehouses: open the starter warehouse, copy its HTTP path (Connection details).
- [ ] Settings, Developer, Access tokens: create a personal access token with a 30-day expiry.
      Store it in Keychain, not in a file:
      `security add-generic-password -a "$USER" -s DATABRICKS_TOKEN -w`
- [ ] In a SQL editor, create the raw schema and volume:
      ```sql
      create schema if not exists workspace.nyc_raw;
      create volume if not exists workspace.nyc_raw.landing;
      ```
- [ ] Install the Databricks CLI (`brew install databricks`) and log in:
      `databricks auth login --host https://<host>`

## Each run

```bash
uv run python ingest/socrata.py                       # refresh data/landing (outside Databricks)
databricks fs cp -r --overwrite data/landing/nyc_open_data \
  dbfs:/Volumes/workspace/nyc_raw/landing/nyc_open_data
export DATABRICKS_HOST=<host>
export DATABRICKS_HTTP_PATH=<http path>
export DATABRICKS_TOKEN=$(security find-generic-password -a "$USER" -s DATABRICKS_TOKEN -w)
export DBT_PROFILES_DIR=.
uv run dbt debug --target databricks                   # connection check
uv run dbt build --target databricks
uv run dbt run-operation apply_governance --target databricks \
  --args '{analysts: nyc_survival_readers, stewards: nyc_survival_stewards}'
```

Schemas land as `workspace.nyc_survival_staging`, `_quarantine`, `_intermediate`, `_marts`
and `_snapshots`.

## Checks after the first run

- [ ] `select * from workspace.nyc_survival_quarantine.qa_summary` matches the DuckDB table in
      `analysis/results.md` row for row (same pull).
- [ ] `select group_type, group_name, months, survival from workspace.nyc_survival_marts.mart_survival_summary`
      matches DuckDB to 4 decimals. Floating point sums can differ in the last digits; anything
      bigger is a dialect bug.
- [ ] Column tags show on `stg_dcwp__licenses` in Catalog Explorer, and a masked column reads `***`
      for a user outside `nyc_survival_stewards`.
- [ ] Note the warehouse time per model from the dbt log and the query history, and commit a
      screenshot of the lineage graph and the query history.

## Things most likely to break

- `read_files` on a volume path inside a table model. If the warehouse refuses it, load the
  parquet once into Delta tables (`create table ... as select * from read_files(...)`) and
  point `macros/landing.sql` at those tables.
- `dbt.date_spine` or `dbt.datediff` rendering differently on Databricks SQL. Both are
  dbt's own cross-database macros, but neither has been run here.
- The correlated `exists (...)` subqueries in `qa_license_issues` (the conversion rule) and
  `int_licenses_valid`. Databricks SQL supports them in WHERE, but the conversion rule uses one
  inside a select expression; if that is refused, rewrite it as a left join on a deduplicated set.
- The spatial join (`int_license_nta2020`). `macros/landing.sql` maps it to `st_geomfromgeojson`,
  `st_point` and `st_contains`, Databricks SQL spatial functions I have not checked are on Free
  Edition. If they are refused, compute the NTA on DuckDB and load
  `int_license_nta2020` as a seed-like table; the rest of the build does not depend on how the
  NTA was found. A row-count match with DuckDB (47,565 placed) is the check.
- The mask function needs `string` columns; the three masked kinds (name, phone, address) are.

## Time and cost

Not measured. The inputs are small (about 75,000 licenses and a few hundred thousand 311 rows),
so the build should take minutes, not hours, on a 2X-Small warehouse once it is warm. Account
setup, token and volume upload are the slower part. Free Edition has no charge; the daily
quota is the only limit.
