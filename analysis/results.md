# Results

Written by `uv run python analysis/analyze.py` from the DuckDB build. Do not edit by hand.

City license file last updated 2026-11-27, the date running licenses are censored at; pulled 2026-12-21. 311 exposure window 2023.

## Data quality

License rows staged: 74,928. Spells kept: 74,064.

| Source | Rule | Action | Rows |
|---|---|---|---|
| 311 | missing_or_invalid_bbl | drop | 7,041 |
| licenses | voided_never_valid | drop | 644 |
| licenses | issue_date_missing_or_placeholder | drop | 164 |
| licenses | ended_on_or_before_issue | drop | 54 |
| licenses | expiration_missing_or_far_future | drop | 32 |
| licenses | ended_before_truncation_date | drop | 3 |
| licenses | duplicate_license_nbr | drop | 2 |
| licenses | premises_outside_nyc_or_no_borough | flag | 8,496 |
| licenses | premises_missing_or_invalid_bbl | flag | 1,825 |
| licenses | closed_by_category_conversion | flag | 985 |
| licenses | premises_point_missing | flag | 638 |
| licenses | point_not_in_any_nta | flag | 81 |
| licenses | point_outside_nyc | flag | 62 |
| licenses | nta_borough_disagrees | flag | 46 |
| licenses | borough_disagrees_with_bbl | flag | 23 |

## Part 1: survival by industry and borough

Kaplan-Meier with delayed entry. 'High loss' means the upper end of the 36-month interval is below the all-Premises figure (63.4%).

| Group | Licenses | 12 months | 36 months (95% CI) | 60 months | High loss |
|---|---|---|---|---|---|
| Premises | 56,612 | 91.4% | 63.4% (62.6% to 64.1%) | 44.6% |  |
| Individual | 17,452 | 78.2% | 43.0% (41.7% to 44.2%) | 29.9% |  |

| Group | Licenses | 12 months | 36 months (95% CI) | 60 months | High loss |
|---|---|---|---|---|---|
| Bronx | 6,579 | 91.2% | 60.5% (58.2% to 62.8%) | 40.8% | yes |
| Brooklyn | 14,146 | 90.7% | 61.2% (59.6% to 62.7%) | 41.8% | yes |
| Queens | 13,933 | 91.3% | 62.8% (61.2% to 64.4%) | 43.0% |  |
| Manhattan | 10,335 | 92.2% | 66.3% (64.4% to 68.1%) | 49.4% |  |
| Staten Island | 3,156 | 93.6% | 70.3% (66.9% to 73.4%) | 50.7% |  |

| Group | Licenses | 12 months | 36 months (95% CI) | 60 months | High loss |
|---|---|---|---|---|---|
| Pedicab Business | 343 | 47.4% | 22.1% (17.3% to 27.2%) | 3.2% | yes |
| Dealer In Products For The Disabled | 2,565 | 89.8% | 52.7% (49.2% to 56.0%) | 33.9% | yes |
| Employment Agency | 360 | 87.0% | 53.5% (44.1% to 62.0%) | 41.5% | yes |
| Pawnbroker | 389 | 67.7% | 53.8% (44.0% to 62.7%) | 44.4% | yes |
| Stoop Line Stand | 2,856 | 89.5% | 53.9% (50.7% to 57.1%) | 36.5% | yes |
| Secondhand Dealer - Auto | 693 | 85.6% | 56.5% (48.8% to 63.4%) | 32.3% |  |
| Electronics | 7,107 | 92.7% | 57.6% (55.3% to 59.8%) | 34.6% | yes |
| Debt Collection Agency | 2,195 | 94.8% | 61.4% (57.3% to 65.2%) | 39.7% |  |
| Secondhand Dealer - General | 5,788 | 91.3% | 61.5% (59.0% to 63.9%) | 42.8% |  |
| Tow Truck Company | 381 | 93.3% | 65.5% (55.2% to 73.9%) | 43.6% |  |
| Home Improvement Contractor | 19,222 | 92.6% | 68.2% (66.9% to 69.4%) | 50.4% |  |
| Tobacco Retail Dealer | 6,758 | 98.2% | 71.3% (68.5% to 73.9%) | 45.5% |  |
| Garage & Parking Lot | 2,490 | 90.2% | 71.6% (68.3% to 74.5%) | 58.6% |  |
| Newsstand | 330 | 100.0% | 80.6% (69.3% to 88.1%) | 71.7% |  |
| Electronic Cigarette Dealer | 2,791 | 98.6% | 82.3% (78.2% to 85.6%) | 65.2% |  |
| Hotel | 839 | 98.5% | n/a (n/a to n/a) | n/a |  |
| Self-Storage Facility | 369 | n/a | n/a (n/a to n/a) | n/a |  |

Issue-year cohorts, 12-month survival. Cohorts issued before 2023 are conditional on lasting into 2023, so they are not comparable with later ones:

| Issued | 12 months |
|---|---|
| 2015 | n/a |
| 2016 | n/a |
| 2017 | n/a |
| 2018 | n/a |
| 2019 | n/a |
| 2020 | n/a |
| 2021 | n/a |
| 2022 | 80.9% |
| 2023 | 92.4% |
| 2024 | 89.2% |
| 2025 | 96.4% |
| 2026 | n/a |

n/a: no license in that cohort was at risk at 12 months. Licenses issued before 2023 only enter the data when they reach 2023, by which time they are past their first year.

Ignoring the deleted history (entry at day 0 for everyone) gives 36-month survival of 88.6% for Premises licenses, against 63.4% with delayed entry.

## Checks fixed in advance

- SQL against lifelines: 24 groups x 3 horizons, largest difference in survival or interval bounds 1.06e-09.
- Business level (Premises, 48,988 businesses): 36-month survival 65.7% (64.9% to 66.5%), against 63.4% at license level.
- Without the 1,017 ended Premises licenses that have no real end date: 36-month survival 64.1% (63.4% to 64.9%).
  - Bronx: 61.6% (primary 60.5%)
  - Brooklyn: 62.0% (primary 61.2%)
  - Manhattan: 67.4% (primary 66.3%)
  - Queens: 63.5% (primary 62.8%)
  - Staten Island: 71.3% (primary 70.3%)

## Deviation from the plan

After the plan was committed I found 985 Premises licenses with status Close whose business holds a newer running license in the merged category. DCWP closed the old license number when it merged the electronics categories in September 2026. These are renumberings, so the build treats them as still running (rule `closed_by_category_conversion`). Under the definition as registered, which counts them as closures:

- All Premises, 36 months: 61.8% as registered, 63.4% corrected.
- Electronics, 36 months: 47.3% as registered, 57.6% corrected.

High-loss flags that change with the correction: Employment Agency (flagged only after the correction), Pawnbroker (flagged only after the correction).

Part 2 is unaffected: every conversion falls after its outcome window closes.

## Part 2: do complaints predict closure

Landmark cohort: 25,201 Premises licenses running on 2024-01-01 with a valid parcel; 8,885 had at least one business complaint at their parcel in 2023, 3,237 at least one HEAT/HOT WATER complaint.

Crude two-year closure risk: 23.1% with complaints, 21.3% without.

| Exposure | Mantel-Haenszel risk ratio | 95% CI |
|---|---|---|
| Business complaint at the parcel in 2023 | 0.98 | 0.93 to 1.03 |
| Placebo: HEAT/HOT WATER at the parcel in 2023 | 1.11 | 1.04 to 1.19 |

Decision rule: risk ratio at least 1.25 (not met), lower bound above 1.0 (not met), placebo excess under half the main excess (not met).

**Verdict: No evidence that business complaints predict closure. Do not use them to target outreach.**

Dose (crude, not tested):

| Business complaints in 2023 | Licenses | Ended within two years |
|---|---|---|
| 0 | 16,316 | 21.3% |
| 1-2 | 5,547 | 23.6% |
| 3 or more | 3,338 | 22.3% |

Without licenses that have no real end date: risk ratio 0.98 (0.93 to 1.03).
