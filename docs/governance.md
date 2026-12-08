# Data governance

The license file is public, but it still names people. For Individual licenses (tow truck
drivers, sightseeing guides, pedicab drivers) the business name is a person's name, and every
row carries a phone number and a street address. Public is not the same as fine to republish
in bulk next to an analysis, so the project treats these columns as PII.

## Where PII lives

| Layer | Schema | PII | Who reads it |
|---|---|---|---|
| Landing parquet | volume `nyc_raw.landing` | yes, as pulled | the ingest job and data stewards |
| Staging | `*_staging` | yes, tagged and masked | stewards; everyone else sees `***` |
| Quarantine | `*_quarantine` | no columns, but joins back to staging by license number | stewards |
| Intermediate | `*_intermediate` | no names or phones; keeps parcel id (BBL) for the 311 join | stewards, engineers |
| Snapshot | `*_snapshots` | no names; Individual license numbers are indirect identifiers | stewards, engineers |
| Marts | `*_marts` | none | analysts, dashboards |

PII columns are listed once, as `meta: {pii: true, pii_kind: ...}` on the staging model
(`models/staging/schema.yml`). Everything else reads that list:

- `tests/assert_no_pii_in_marts.sql` fails the build if any mart table has a column whose
  name matches a tagged column.
- `macros/apply_governance.sql` (Databricks) turns the same list into Unity Catalog column
  tags, puts a mask on name, phone and address columns, and grants the reader group the marts
  schema only.
- `ingest/make_fixture.py` nulls the same columns before writing the sample that is committed
  for CI, and rounds coordinates to about a kilometre.

Marts stop at neighborhood grain (borough, NTA, ZIP, community board). The parcel id stays in
intermediate. A license number is public and is kept as the fact key.

## Unity Catalog plan

1. Catalog `workspace` (Free Edition default), schemas created by dbt per layer.
2. Groups: `nyc_survival_stewards` (full read), `nyc_survival_readers` (marts only).
3. After each build on Databricks:
   `dbt run-operation apply_governance --target databricks --args '{analysts: nyc_survival_readers, stewards: nyc_survival_stewards}'`
4. Check: as a reader, `select contact_phone from <catalog>.<schema>_staging.stg_dcwp__licenses limit 1`
   returns `***`, and `select * from <catalog>.<schema>_staging.stg_dcwp__licenses` without
   a grant fails.

Status: the macro compiles; it has not run against a workspace. Free Edition has one user,
so the group checks need a second identity or a service principal to prove.

## Retention

The source deletes licenses that ended before about 2022-12-30. The dbt snapshot
(`snapshots/snap_licenses.yml`, model `snap_license_status`) keeps every status change from the
first pull onward, which is how real end dates for surrendered and revoked licenses start to
accrue. It reads `int_license_status`: license number, status and dates, no names or
addresses. An Individual license number still joins to a person's name in the public file, so
the weekly refresh commits only premises licenses to `history/license_status.parquet`, and
a fresh runner restores those. Individual status history is not kept across runners.

## The forecast ledger

`forecast/ledger.csv` (addendum 2) holds one model score per premises license due for a 2027
renewal, keyed by license number. It has no names or addresses, but a premises license number
joins to a business name in the public file, so the ledger is, in effect, a per-business list
of estimated chances of not renewing. That is the one place the repo publishes below
neighborhood grain. It is kept because a forecast can only be checked later if its scores are
fixed in public now. The scores come from a frozen model and features that are themselves public,
so they add no fact about any business; they are not a judgment of any business and should not be
used as one. The site publishes only counts and aggregate capture figures, never a per-license
score. Individual licenses are never scored.

The same fixture rule as for Individual history applies to the CI sample: since 2026-12-08,
`ingest/make_fixture.py` replaces Individual license numbers and business ids with a hash, and
the committed sample was rewritten in history while the repository was private. A force-push
leaves the old commits reachable on GitHub by hash, so the repository is to be recreated from
the rewritten history before it is made public.
