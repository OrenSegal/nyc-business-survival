# How long do licensed NYC businesses last, and do 311 complaints predict closure?

**Live site: [orensegal.github.io/nyc-business-survival](https://orensegal.github.io/nyc-business-survival/)**

A dbt project and a short analysis on two NYC open datasets: the city's business licenses
(DCWP) and 311 complaints. It asks which kinds of licensed businesses, and which boroughs,
lose the most licenses in the first three years, and whether complaints at a business's
address in one year predict that its license ends in the next two. The use case is deciding
where the licensing department should spend pre-renewal outreach. The plan, metrics and
decision rules were committed before any result ([`docs/prereg.md`](docs/prereg.md), first commit).

**Short answer: about 63% of storefront and other premises licenses are still running three
years after they were first issued. Bronx and Brooklyn sit below that line, and so do
pedicab businesses (22%), stoop line stands, dealers in products for the disabled and
electronics stores. Complaints do not help pick who will close: licenses at addresses with a
business complaint in 2023 ended at the same rate over the next two years as those without
(risk ratio 0.98, 95% CI 0.93 to 1.03). A placebo, heating complaints in the same building,
predicted closure slightly (1.11). The only signal found is a building-level one, not the
complaints a business draws. By the pre-set rule, complaints
should not be used to target outreach.**

**A second test, pre-registered before it ran ([`docs/prereg-renewal.md`](docs/prereg-renewal.md)):
almost every recorded license end falls on its type's fixed renewal date, and about 21% lapse at
each renewal.
A model fit on 2023-2024 renewals reached 16.2% of the 2025-2026 lapses when contacting the
top 10%, against 13.6% for ranking by license type and 10% at random. That misses both bars
set in advance: ranking licenses before a renewal adds little over contacting everyone due.
Whether outreach changes renewals was not tested.**

**A third, still open: the same methods, refit on the 2025-26 renewals and frozen on 2026-12-07,
have scored 2027 renewals that had not happened yet ([`docs/prereg-renewal-2.md`](docs/prereg-renewal-2.md)). They are
graded as the dates pass, in a local run, because the per-license scores stay out of git; the
verdicts are due in February 2028. There is no result yet.**

What the tests say is worth building, and for whom, is in [`docs/product.md`](docs/product.md): the
value is in how many licenses lapse at each renewal date, not in who. The website leads with that
2027 renewal planner ([`exports/planner/`](exports/planner/) has the same calendar as CSV).

The [website](https://orensegal.github.io/nyc-business-survival/) is static HTML and d3 in
[`site/`](site/), deployed to GitHub Pages on every change and after each weekly refresh. To view
it locally: `python3 -m http.server -d site`. There is also a per-neighborhood feed for Scouted, my
pre-opening venue briefing service, keyed to the same 2020 neighborhoods
([`exports/scouted/`](exports/scouted/), contract in
[`docs/scouted-integration.md`](docs/scouted-integration.md)).

![Premises licenses still running, by borough](charts/survival_by_borough.png)

## The data, and the trap in it

- [DCWP Issued Licenses](https://data.cityofnewyork.us/d/w7w3-xahh): 74,928 rows, last
  updated by the city on 2026-11-27. One row per license, with its first issuance date, current
  expiration date and current status.
- [2020 Neighborhood Tabulation Areas](https://data.cityofnewyork.us/d/9nt8-h7nd): 262 polygons,
  the same geography Scouted uses.
- [311 Service Requests](https://data.cityofnewyork.us/d/erm2-nwe9), calendar 2023 only, five
  complaint types: Noise - Commercial, Consumer Complaint, Food Establishment and Food Poisoning
  (about the business), and HEAT/HOT WATER (the placebo). 332,416 rows.

The license file looks like a history but is a snapshot. The city deletes licenses that ended
long ago. Ended licenses in the file almost all expire on or after 2022-12-31, and the share
of each issuance year still active is higher for 2010 (0.69) than for 2022 (0.45). Older
cohorts hold only the businesses that survived.

A plain Kaplan-Meier curve ignores that. It says 89% of premises licenses last three years
(88.6%). Done properly, with each license entering the risk set only from the date it could
first have been seen (2022-12-30, or its issuance if later), the figure is 63.4%. Every result
here uses the second method, called delayed entry or left truncation. One consequence is in
the cohort table in [`analysis/results.md`](analysis/results.md): licenses issued before 2023
have no first-year estimate, because the data cannot see their first year.

## Method

**Unit.** One license. A business can hold licenses in several categories; a business-level
version (a business ends when its last license ends) is a check.

**Clock.** Days since first issuance. A license ends when its status is Expired, Failed to
Renew, Surrendered, Revoked, Close or Out of Business, on its expiration date. Active, Ready
for Renewal and Suspended licenses are still running. They are censored on the day the city last
updated the file, not the day it was pulled, so pulling the same file again changes nothing.

**Part 1.** Kaplan-Meier with delayed entry, computed in SQL
([`mart_survival_curve`](models/marts/mart_survival_curve.sql)), with log-log Greenwood 95%
intervals. A group is "high loss" when the top of its 36-month interval is below the
all-premises figure. The same curves are recomputed with `lifelines` in Python. The
pre-registered tolerance was 0.001; the largest difference across 24 groups and 3 horizons is
1.06e-09. It used to be 3.7e-07: a unit test with hand-computed values showed that dbt's
`type_float()` is a 32-bit REAL on DuckDB, so the curve now uses `double`.

**Part 2.** A landmark design, so complaints are always counted before the outcome. Cohort:
25,201 premises licenses with a valid parcel id (BBL), issued by 2023-01-01 and still running
on 2024-01-01. Exposure: any business complaint at the same parcel in 2023. Outcome: the
license ended before 2026-01-01. Effect: Mantel-Haenszel risk ratio across industry by borough
strata, with a Greenland-Robins interval. The placebo exposure is a HEAT/HOT WATER complaint at
the same parcel: a landlord's problem, not the business's. The rule: use complaints only if the
risk ratio is at least 1.25, its interval is above 1, and the placebo's excess is less than half
the main one.

## Results

Three-year survival, premises licenses. Full tables, with 12 and 60 months, in
[`analysis/results.md`](analysis/results.md).

| Group | Licenses | 36 months (95% CI) | High loss |
|---|---|---|---|
| All premises | 56,612 | 63.4% (62.6% to 64.1%) | |
| Bronx | 6,579 | 60.5% (58.2% to 62.8%) | yes |
| Brooklyn | 14,146 | 61.2% (59.6% to 62.7%) | yes |
| Queens | 13,933 | 62.8% (61.2% to 64.4%) | |
| Manhattan | 10,335 | 66.3% (64.4% to 68.1%) | |
| Staten Island | 3,156 | 70.3% (66.9% to 73.4%) | |
| Pedicab Business | 343 | 22.1% (17.3% to 27.2%) | yes |
| Dealer In Products For The Disabled | 2,565 | 52.7% (49.2% to 56.0%) | yes |
| Stoop Line Stand | 2,856 | 53.9% (50.7% to 57.1%) | yes |
| Electronics | 7,107 | 57.6% (55.3% to 59.8%) | yes |
| Home Improvement Contractor | 19,222 | 68.2% (66.9% to 69.4%) | |
| Electronic Cigarette Dealer | 2,791 | 82.3% (78.2% to 85.6%) | |

Individual licenses (tow truck drivers, sightseeing guides and the like) last less:
43.0% at three years.

| Complaints question | Risk ratio | 95% CI |
|---|---|---|
| Business complaint at the parcel in 2023 | 0.98 | 0.93 to 1.03 |
| Placebo: HEAT/HOT WATER at the parcel in 2023 | 1.11 | 1.04 to 1.19 |

Crude two-year closure risk was 23.1% with complaints and 21.3% without; within industry and
borough the gap disappears. Licenses with three or more complaints closed at 22.3%, no higher
than those with one or two (23.6%).

**Checks fixed in advance.** At business level, three-year survival is 65.7%. Dropping the 1,017
ended licenses that have no real end date (see Limits) gives 64.1%, and the borough order does
not change. Without them, the complaints risk ratio is still 0.98 (0.93 to 1.03).

## Neighborhoods and outreach (exploratory, not in the plan)

Each premises license is placed in a 2020 NTA by its own point (DuckDB spatial, point in
polygon): 47,565 of 49,121 licenses with a point. 139 neighborhoods have at least 150 premises
licenses; the rest are shown as too few rather than estimated. Three-year survival runs from
45.0% (Crown Heights North) to 82.7% (Park Slope), but most intervals are wide, so the map is
for orientation, not ranking.

The outreach list on the page crosses license type with borough (at least 150 licenses per
cell) and ranks cells by licenses running today times the shortfall against the city figure.
Nine cells have their whole 36-month interval below 63.4%; the largest are dealers in
products for the disabled in Brooklyn (728 running, 48.5%) and electronics stores in the Bronx
(877 running, 53.7%). These cuts were chosen after the plan was written, so they are leads to
check, not findings.

## Who will not renew (addendum 1, pre-registered)

Profiling the renewal calendar showed that most license types renew on one fixed date: Home
Improvement Contractor licenses on 28 February of odd years, Secondhand Dealer - General on 31
July of odd years, Stoop Line Stands on 31 March of even years, and almost every recorded end
falls on that date (exceptions: mid-term surrenders and closures, and garages, whose dates follow
each license). So a 36-month figure compares types that get one renewal in three years with types
that get two.

The addendum was committed (a1e0f57) before any cohort was built. For 15 license types that
renew on one date, a training renewal (2023 or 2024) and a test renewal two years later; every
license due on each date, with features as known 90 days before it (type, borough, years
licensed, whether the business holds another license, valid parcel id). A logistic model and the
type rule are fit on training renewals only; the published flags from Part 1 used all the data,
so they are not reused. Full output in [`analysis/renewal.md`](analysis/renewal.md).

| Contact the top | Model reaches | Type rule reaches | Random |
|---|---|---|---|
| 5% | 9.0% | 7.0% | 5% |
| 10% | 16.2% | 13.6% | 10% |
| 20% | 28.5% | 25.2% | 20% |

25,731 training renewals (21.4% lapsed), 25,581 test renewals (20.9%), none unresolved. The
model's lead at 10% is 2.6 points (95% bootstrap interval 1.7 to 3.5): real, but under the
5 points set in advance, and neither ranking reaches the 20% bar. The model is calibrated on
test (mean prediction 0.6 points high, slope 0.81, just inside the 0.8 bound). AUC 0.60 against
0.55. The verdict by the pre-set rule is "neither": ranking adds little over contacting everyone
due. Whether contact changes anything was not tested. The strongest single
signal is tenure: 28.8% of licenses under two years old lapsed at the test renewal, against
16.1% of those held eight years or more. Types differ less than Part 1 suggests once each is
compared at one renewal: test rates run from 7.8% to 32.6%, and the six largest types sit
between 14% and 31%.

## A forecast graded on renewals that had not happened (addendum 2, pre-registered)

The 2025-26 renewals are spent: every choice above was made after seeing them, so a new model
judged on them would prove little. Addendum 2 was committed (e1dcd11) before any of the
following was fit. On the 2026-12-07 pull, three rankers were fit on the 25,581 resolved 2025-26
renewals and frozen in [`forecast/`](forecast/), with SHA-256 hashes in `manifest.json`: the
type rule, the addendum 1 logistic model, and a gradient-boosted challenger (scikit-learn
`HistGradientBoostingClassifier`, settings fixed in the addendum, no tuning).

Each 2027 renewal of the 10 types whose last test date was in 2025 is scored at the first
refresh on or after its date minus 90 days, with features as of that day, and appended to
`forecast/ledger.csv`. That file holds a score per license, so it is kept out of git (a
deviation from addendum 2, decided 2026-12-08); at each scoring the SHA-256 of the ledger so far
is appended to [`forecast/ledger_commitments.csv`](forecast/ledger_commitments.csv), so the
ledger can be shown unchanged when it is graded or opened. Scoring and grading therefore run
where the ledger lives, not on the GitHub runner. `verify` fails if the ledger no longer
matches any published hash, and every use fails if a frozen file no longer matches its hash.
The ledger keeps six decimals, which drops the rule's borough tie-break, so grading rebuilds the
rule's score from the frozen rates and each license's borough in the current file (found
2026-12-21, before any date was graded). Each date is graded 90 days after it; the
verdicts (logistic against the rule, by the addendum 1 bars; boosted against logistic, by at
least 2 points with an interval above 0 and calibration passing) use all 2027 dates pooled, at
the first refresh on or after 2028-02-01. Status and schedule in
[`analysis/forecast.md`](analysis/forecast.md).

So far 16,463 licenses are scored: Debt Collection Agency (due 2027-01-31), Home Improvement
Contractor (2027-02-28) and Dealer In Products For The Disabled (2027-03-15). No date has been graded.

Post hoc, and deciding nothing: fit on 2023-24 and scored on the spent 2025-26 renewals, the
boosted model reaches 16.2% of lapses at 10% contacted, the same as the logistic model (16.1%
with this tie-break), with AUC 0.604 against 0.598 and a worse calibration slope (0.73 against
0.81). Whether that is because five coarse features leave little interaction to find was not
tested.

## Deviation from the plan

After committing the plan I found 985 licenses with status Close whose business holds a newer,
running license in the same merged category, issued while the old one was still valid. In September 2026 DCWP folded "Electronics Store"
and "Electronic & Home Appliance Service Dealer" into "Electronics" and reissued licenses under
new numbers. Counted as closures, as the plan's definition would, they cut electronics
three-year survival from 57.6% to 47.3% and the all-premises figure from 63.4% to 61.8%. The
build treats them as still running (rule `closed_by_category_conversion`). Two borderline
industries (Employment Agency, Pawnbroker) are flagged high loss only
under the corrected figure, so I leave them out of the short answer. Part 2 is unaffected: every converted license
expires after its outcome window closes, which `analysis/analyze.py` asserts.

Two smaller departures from the written plan. The truncation date in the build is 2022-12-30,
not 2022-12-31, so that licenses expiring on 2022-12-31 enter the risk set before they end.
The intervals are Greenwood on the log(-log) scale, the variant lifelines reports, because a
plain Greenwood interval can run past 0 or 1.

**Added 2026-12-21: the censoring date.** The plan censors running licenses on the pull date. The
city had not changed the file since 2026-11-27, so each weekly pull added days of survival that
nobody had observed: the same 74,928 rows gave 63.6% on the 2026-12-07 pull and 64.0% on the
2026-12-21 one. Licenses are now censored on the day the city last updated the file, which gives
63.4%, and every figure here is restated on that basis. It also counts 1,017 ended licenses
without a real end date where the plan's rule counted 982. The pre-registrations keep their original
wording and numbers. The complaints result, the renewal test and the 2027 renewals scored so far do
not move.

## Data quality

Each rule is a model in [`models/quarantine/`](models/quarantine/) that sets rows aside and
counts them, instead of dropping them silently. From this run:

| Rule | Action | Rows |
|---|---|---|
| Voided license (never valid) | drop | 644 |
| Issuance date missing or the 1900-12-31 placeholder | drop | 164 |
| Ended on or before it was issued | drop | 54 |
| Expiration missing or after 2035 (2056, 2100) | drop | 32 |
| Ended before the truncation date (should not exist) | drop | 3 |
| Duplicate license number | drop | 2 |
| Premises outside NYC or without a borough | flag | 8,496 |
| Premises without a valid parcel id | flag | 1,825 |
| Closed by the category conversion | flag | 985 |
| Premises without a point | flag | 638 |
| Point not inside any 2020 NTA | flag | 81 |
| Point outside the NYC bounding box | flag | 62 |
| NTA borough disagrees with the license's borough | flag | 46 |
| Borough disagrees with the parcel id's borough digit | flag | 23 |
| 311 complaint without a valid parcel id | drop | 7,041 |

Flagged licenses stay in the survival curves but leave any result that needs a location. A
test checks that every staged license is either a spell or set aside, never both.

## Governance

Business names (a person's name for individual licenses), phones and street addresses are
tagged as PII once, in the staging docs. A test fails the build if any mart has one of those
columns; I checked that it fails when one is planted. Marts stop at neighborhood grain and
never carry the parcel id. On Databricks, a macro turns the same tags into Unity Catalog column
tags and masks and grants readers the marts schema only. The CI sample has PII nulled and
coordinates rounded. The status snapshot has no names or addresses; the refresh workflow
commits its premises rows only, since an Individual license number leads back to a person. Details in [`docs/governance.md`](docs/governance.md).

## Limits

- **No real closure date for some licenses.** Surrendered, Revoked and Close licenses often keep
  a future expiration date, so the end date used is the day the city last updated the file, later
  than the truth. That pushes survival up. Dropping them moves three-year survival by under a
  point. The dbt snapshot records status changes from now on, so real end dates accrue with each
  pull.
- **A license is not a business.** Licensing ends for reasons other than closing (moving,
  changing category, a license no longer required). The business-level check moves the
  headline by about two points, which is a floor on this, not a full answer.
- **A parcel is not a business.** 311 complaints are matched by parcel id. In a large building
  with many tenants, a complaint may be about someone else. That dilutes any real effect, so
  "no evidence" is not "no effect".
- **A period estimate.** Because older history is deleted, every age's closure rate is observed
  only in 2023 to 2026 and pooled across cohorts. The curve describes recent conditions, not how
  a 2015 cohort actually fared.
- **One exposure year, one landmark.** Complaints in 2023, outcomes in 2024-2025. A different
  year could differ.
- **36 months mixes renewal counts.** Licenses can only end on their type's renewal date, and
  types renew yearly or every two years, so Part 1's 36-month figure compares types with
  different numbers of renewals. The renewal test compares one renewal each.
- **Training features near the deleted history.** Features are dated 90 days before each renewal.
  For the 2023 renewals of three types (16,495 training rows) that date is before 2022-12-30, so
  another license the business held then may have been deleted, undercounting "holds another
  license" in training only. The type rule does not use that feature, so the verdict cannot turn
  on it.
- **The renewal test's types and dates are pinned** ([`seeds/renewal_schedule.csv`](seeds/renewal_schedule.csv))
  from the 2026-12-07 pull, so the weekly refresh reruns the same test on updated statuses. The
  site shows types with at least 150 licenses due at both renewals.
- **The renewal test covers one-date types only.** Tobacco, Electronic Cigarette, Newsstand and
  Electronics licenses renew on more than one date (or were renumbered) and are left out.
- **The deleted history is inferred from the data.** The truncation date comes from what is
  missing, not from a city retention policy I could find.
- **Databricks not run.** The Databricks target parses in CI. It has not been run against a
  workspace; see [`docs/databricks.md`](docs/databricks.md).

## Attacks I tested, and what is left

Tested: survivorship from the deleted history (delayed entry, and the naive number shown next to
it), a category rename faking churn (the industry map, then the conversion rule), counting
complaints after the outcome (landmark design and a test), a building effect passing for a
business effect (placebo complaints), mix of industry and borough (stratified risk ratio), end
dates I had to impute (dropping them), license against business grain, an SQL estimator bug
(lifelines cross-check), estimates past the data (horizons with no one at risk report n/a),
PII leaking into marts (test, checked to fail), a ranking that only looks good in-sample
(temporal holdout with the baseline refit on training data), and features written after the
renewal (no current status or expiration as a feature, and a test).

Not covered: a real closure date, tenants within a parcel, other 311 years, other outcome
windows, and a Databricks run.

## What runs unattended, and what stops it

The weekly refresh pulls, builds, snapshots and publishes with nobody watching. These stop it
or flag it before a wrong number ships:

- **Short pull.** `ingest/history.py guard` refuses to build if the license pull has under 97% of
  the last pull's rows (a Socrata 503 mid-page could cause one). Checked by planting a larger
  previous count.
- **Moving truncation date.** Every survival figure assumes the city deleted closures before
  2022-12-30. `assert_truncation_holds` fails if the earliest real end date moves more than a
  month past that, which would otherwise quietly inflate every figure. Checked to fail with an
  earlier date.
- **Deletions are recorded.** The snapshot uses dbt's `hard_deletes: new_record`, so a license
  that disappears gets a row instead of vanishing; `history/pull_stats.csv` counts them each week.
  Checked by deleting a license in a copy of the database. This is the one way to measure the
  city's deletion policy directly instead of inferring it.
- **Same file again.** The city does not update the file every week. The refresh still builds and
  tests, but commits only when the city's update date has moved, so an old file is never
  published under a new date. That date is kept with each pull in `history/pull_stats.csv`.
- **Stale data** warns once the city's file is 10 days old; **the site data** must exist and carry
  every block the page reads, or CI fails.
- **Estimators.** The SQL Kaplan-Meier matches lifelines; the Mantel-Haenszel code must meet two
  identities (one stratum gives the crude ratio and its textbook variance; strata with equal
  ratios give exactly that ratio); the renewal script checks its logistic fit, capture and AUC
  on data with known answers.
- **The forecast cannot be quietly redone.** The refresh fails if a frozen ranker no longer
  matches its SHA-256 or if the ledger no longer matches a published hash; CI loads the
  frozen files on Linux and must reproduce 15 golden scores to 1e-9, and grades a synthetic
  resolved cohort end to end. The verdict is written once to `forecast/verdict.json` and read
  back, never recomputed.

A clean-clone run of the refresh steps found two bugs that local runs hid: dlt kept its state in
`~/.dlt`, so a second checkout wrote into the first, and `.gitignore` excluded `site/data`, so
the deployed site would have had no data. Both are fixed.

The README numbers are from the city file last updated on 2026-11-27. The site and the Scouted feed
move when the city updates it; the README does not.

Left out on purpose: incremental models (the inputs are small), a semantic layer, SQL lint and
ADRs. None changes a number or catches a failure the checks above miss.

## How it is built

```
ingest/socrata.py        dlt: licenses (replace), 2020 NTAs, 311 (incremental by month) to parquet
ingest/make_fixture.py   the PII-free sample CI runs on
ingest/make_scouted_map.py  2020 NTA to Scouted neighborhood seed
ingest/history.py        pull-size guard; checks whether the city's file moved; restores and saves
                         the status snapshot between runs
models/staging/          types and names; PII tagged here and nowhere later
models/quarantine/       data quality rules, one row per broken rule, and a summary
models/intermediate/     valid licenses, NTA by point in polygon, one survival spell per license,
                         complaints per parcel
models/marts/            star schema: fct_license_spells; dim_business, dim_industry,
                         dim_location, dim_date; survival curve and summary; landmark cohort;
                         renewal cohorts
snapshots/               license status history from the first pull on (no names)
tests/                   reconciliation, clock, curve shape, no look-ahead, no PII in marts,
                         freshness; unit tests for survival by hand, the censor date and renewal features
seeds/                   industry map, NTA to Scouted neighborhood
macros/                  landing (the one DuckDB/Databricks difference), apply_governance
analysis/analyze.py      lifelines cross-check, checks, risk ratios, results.md, the chart,
                         site/data and the Scouted feed (no cell under 150 licenses)
analysis/renewal.py      the renewal test: model, type rule, bootstrap, verdict
site/index.html          the page
.github/workflows/       ci.yml on the sample; refresh.yml weekly pull, build, commit
```

`dbt build` runs 89 nodes: 3 seeds, 21 models, 1 snapshot, 60 data tests, 3 unit tests and 1
exposure (the page). The curve and summary marts have enforced contracts. The SQL sticks to
dbt's cross-database macros; the adapter switches are where raw files are read and the two
spatial calls ([`macros/landing.sql`](macros/landing.sql)). CI builds the sample, runs the lifelines
cross-check on it, and parses the Databricks target.

## Run it

DuckDB (this is what produced every number above):

```bash
uv sync
uv run python ingest/socrata.py        # about 7 minutes: licenses 2, 311 for 2023 5
export DBT_PROFILES_DIR=.
uv run dbt build                       # about 30 seconds
uv run python analysis/analyze.py      # results.md, the chart, site/data, the Scouted feed
uv run python analysis/renewal.py      # renewal.md and the renewal block of site/data
```

Without downloading anything, on the committed sample (numbers will differ):

```bash
export DBT_PROFILES_DIR=.
uv run dbt build --vars '{landing_path: fixtures, min_industry_licenses: 50}'
uv run python analysis/analyze.py --check
```

Databricks Free Edition: ingest locally, upload the parquet to a Unity Catalog volume, then
`uv run dbt build --target databricks`. The step-by-step checklist is in
[`docs/databricks.md`](docs/databricks.md).

The site deploys only while the repository variable `PAGES_ENABLED` is `true`. In a fork, set
Settings > Pages > Source to GitHub Actions first, then the variable.

Status: DuckDB verified end to end. CI, the weekly refresh and the deploy run on GitHub. Databricks
parses, not run.

MIT licence.
