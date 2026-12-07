# Results

Written by `uv run python analysis/analyze.py` from the DuckDB build. Do not edit by hand.

License data pulled 2026-12-07. 311 exposure window 2023.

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

Kaplan-Meier with delayed entry. 'High loss' means the upper end of the 36-month interval is below the all-Premises figure (63.6%).

| Group | Licenses | 12 months | 36 months (95% CI) | 60 months | High loss |
|---|---|---|---|---|---|
| Premises | 56,612 | 91.5% | 63.6% (62.9% to 64.4%) | 44.9% |  |
| Individual | 17,452 | 78.3% | 43.3% (42.0% to 44.5%) | 30.1% |  |

| Group | Licenses | 12 months | 36 months (95% CI) | 60 months | High loss |
|---|---|---|---|---|---|
| Bronx | 6,579 | 91.2% | 60.9% (58.6% to 63.1%) | 41.1% | yes |
| Brooklyn | 14,146 | 90.8% | 61.5% (59.9% to 63.0%) | 42.2% | yes |
| Queens | 13,933 | 91.3% | 63.1% (61.5% to 64.6%) | 43.3% |  |
| Manhattan | 10,335 | 92.3% | 66.6% (64.7% to 68.4%) | 49.7% |  |
| Staten Island | 3,156 | 93.7% | 70.6% (67.2% to 73.7%) | 50.9% |  |

| Group | Licenses | 12 months | 36 months (95% CI) | 60 months | High loss |
|---|---|---|---|---|---|
| Pedicab Business | 343 | 47.4% | 22.1% (17.3% to 27.2%) | 3.3% | yes |
| Dealer In Products For The Disabled | 2,565 | 89.9% | 53.1% (49.6% to 56.5%) | 34.3% | yes |
| Employment Agency | 360 | 87.0% | 53.7% (44.4% to 62.2%) | 41.7% | yes |
| Pawnbroker | 389 | 67.9% | 54.1% (44.3% to 62.9%) | 44.6% | yes |
| Stoop Line Stand | 2,856 | 89.6% | 54.2% (51.0% to 57.3%) | 36.8% | yes |
| Secondhand Dealer - Auto | 693 | 85.6% | 56.6% (48.9% to 63.6%) | 32.6% | yes |
| Electronics | 7,107 | 92.7% | 57.9% (55.6% to 60.1%) | 34.9% | yes |
| Debt Collection Agency | 2,195 | 94.8% | 61.6% (57.5% to 65.4%) | 39.9% |  |
| Secondhand Dealer - General | 5,788 | 91.4% | 61.8% (59.3% to 64.2%) | 43.1% |  |
| Tow Truck Company | 381 | 93.3% | 65.6% (55.4% to 74.0%) | 43.9% |  |
| Home Improvement Contractor | 19,222 | 92.6% | 68.4% (67.1% to 69.6%) | 50.7% |  |
| Garage & Parking Lot | 2,490 | 90.2% | 71.7% (68.5% to 74.6%) | 58.8% |  |
| Tobacco Retail Dealer | 6,758 | 98.2% | 71.8% (69.0% to 74.3%) | 45.9% |  |
| Newsstand | 330 | 100.0% | 80.6% (69.4% to 88.1%) | 71.9% |  |
| Electronic Cigarette Dealer | 2,791 | 98.6% | 82.4% (78.3% to 85.7%) | 65.3% |  |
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

Ignoring the deleted history (entry at day 0 for everyone) gives 36-month survival of 88.6% for Premises licenses, against 63.6% with delayed entry.

## Checks fixed in advance

- SQL against lifelines: 24 groups x 3 horizons, largest difference in survival or interval bounds 1.06e-09.
- Business level (Premises, 48,988 businesses): 36-month survival 66.0% (65.2% to 66.8%), against 63.6% at license level.
- Without the 982 ended Premises licenses that have no real end date: 36-month survival 64.4% (63.6% to 65.2%).
  - Bronx: 61.8% (primary 60.9%)
  - Brooklyn: 62.3% (primary 61.5%)
  - Manhattan: 67.7% (primary 66.6%)
  - Queens: 63.7% (primary 63.1%)
  - Staten Island: 71.5% (primary 70.6%)

## Deviation from the plan

After the plan was committed I found 985 Premises licenses with status Close whose business holds a newer running license in the merged category. DCWP closed the old license number when it merged the electronics categories in September 2026. These are renumberings, so the build treats them as still running (rule `closed_by_category_conversion`). Under the definition as registered, which counts them as closures:

- All Premises, 36 months: 62.1% as registered, 63.6% corrected.
- Electronics, 36 months: 47.7% as registered, 57.9% corrected.

High-loss flags that change with the correction: Employment Agency (flagged only after the correction), Pawnbroker (flagged only after the correction), Secondhand Dealer - Auto (flagged only after the correction).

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
