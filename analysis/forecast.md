# 2027 renewal forecast (docs/prereg-renewal-2.md)

Three rankers were refit on 25,581 resolved 2025-26 renewals (20.9% not renewed) and frozen on the 2026-12-07 pull: the type rule and the logistic model, by the same methods as addendum 1, and a gradient-boosted challenger. Their file hashes are in `forecast/manifest.json`; the refresh checks them before every use.

Latest pull: 2026-12-21. Licenses scored so far: 16,463. The verdicts are fixed at the first refresh on or after 2028-02-01.

| Type | Due | Cohort now | Scored | Scored on | Scored from | Graded from | Status |
|---|---|---|---|---|---|---|---|
| Debt Collection Agency | 2027-01-31 | 1,330 | 1330 | 2026-12-07 | 2026-11-02 | 2027-05-01 | scored, waiting |
| Home Improvement Contractor | 2027-02-28 | 13,425 | 13425 | 2026-12-07 | 2026-11-30 | 2027-05-29 | scored, waiting |
| Dealer In Products For The Disabled | 2027-03-15 | 1,708 | 1708 | 2026-12-21 | 2026-12-15 | 2027-06-13 | scored, waiting |
| Garage & Parking Lot | 2027-03-31 | 1,655 | - | - | 2026-12-31 | 2027-06-29 | not yet scored |
| Pawnbroker | 2027-04-30 | 274 | - | - | 2027-01-30 | 2027-07-29 | not yet scored |
| Scrap Metal Processor | 2027-06-30 | 81 | - | - | 2027-04-01 | 2027-09-28 | not yet scored |
| Secondhand Dealer - Auto | 2027-07-31 | 440 | - | - | 2027-05-02 | 2027-10-29 | not yet scored |
| Secondhand Dealer - General | 2027-07-31 | 4,006 | - | - | 2027-05-02 | 2027-10-29 | not yet scored |
| Car Wash | 2027-10-31 | 180 | - | - | 2027-08-02 | 2028-01-29 | not yet scored |
| Pedicab Business | 2027-11-01 | 44 | - | - | 2027-08-03 | 2028-01-30 | not yet scored |

At graded dates: 0 ledger rows no longer in the cohort, 0 cohort rows not in the ledger, 0 unresolved; all left out of grading.

No due date has reached its grading date, so there is no forecast result yet.

## How many will lapse (addendum 3)

Naive: the type's 2025-26 rate times licenses scored. Model: the sum of frozen logistic probabilities. The 80% interval comes from how far types moved between the last two renewals.

| Type | Due | Licenses | Naive | 80% interval | Model | Actual |
|---|---|---|---|---|---|---|
| Dealer In Products For The Disabled | 2027-03-15 | 1,708 | 528 | 283 to 609 | 557 | not yet |
| Debt Collection Agency | 2027-01-31 | 1,330 | 303 | 162 to 349 | 301 | not yet |
| Home Improvement Contractor | 2027-02-28 | 13,425 | 2,678 | 1,435 to 3,087 | 2,639 | not yet |

## Exploratory, post hoc: the challenger on the spent addendum 1 split

Fit on 25,731 2023-24 renewals, scored on 25,581 2025-26 renewals that were already seen. This decides nothing; it is here so the challenger is not a black box. Ties are broken by a hash of the license number here, so the logistic figures can differ from addendum 1's by a tenth of a point.

| Contact the top | Rule | Logistic | Boosted |
|---|---|---|---|
| 5% | 7.0% | 9.0% | 8.5% |
| 10% | 13.6% | 16.1% | 16.2% |
| 20% | 25.3% | 28.5% | 29.3% |

AUC: rule 0.547, logistic 0.598, boosted 0.604. Brier: logistic 0.1621, boosted 0.1620. Calibration slope: logistic 0.81, boosted 0.73.

Counts, same split: weighted error 7.2% for the naive type rate, 7.4% for the logistic model. Without Home Improvement Contractor, 53.7% of the licenses: 13.6% and 13.8%. One backtest, one renewal step.
