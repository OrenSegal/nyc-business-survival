# Renewal test (docs/prereg-renewal.md)

Training renewals: 25,731 (21.4% not renewed). Test renewals: 25,581 (20.9% not renewed). Unresolved at the pull: 0.

| Contact the top | Model captures | Type rule captures | Random |
|---|---|---|---|
| 5% | 9.0% | 7.0% | 5% |
| 10% | 16.2% | 13.6% | 10% |
| 20% | 28.5% | 25.2% | 20% |

Difference at 10%, model minus rule: +2.6 points (95% bootstrap interval +1.7 to +3.5).
AUC: model 0.598, rule 0.547. Brier (model): 0.1621.
Calibration on test: mean predicted minus observed +0.6 points, slope 0.81 (passes).

Not renewed at the test renewal, by years licensed (descriptive): under 2 28.8%, 2 to 4 27.3%, 4 to 8 20.3%, 8 or more 16.1%.

**Verdict: Neither ranking passes the bars set in advance. Ranking adds little over contacting everyone due.**

Counting unresolved as not renewed: verdict neither.

## Non-renewal by type and date

| Type | Split | Due | Licenses | Not renewed |
|---|---|---|---|---|
| Car Wash | train | 2023-10-31 | 179 | 24.6% |
| Car Wash | test | 2025-10-31 | 201 | 23.9% |
| Dealer In Products For The Disabled | train | 2023-03-15 | 1,096 | 28.4% |
| Dealer In Products For The Disabled | test | 2025-03-15 | 1,235 | 30.9% |
| Debt Collection Agency | train | 2023-01-31 | 1,542 | 24.6% |
| Debt Collection Agency | test | 2025-01-31 | 1,371 | 22.8% |
| Employment Agency | train | 2024-05-01 | 268 | 22.0% |
| Employment Agency | test | 2026-05-01 | 266 | 16.2% |
| Garage & Parking Lot | train | 2023-03-31 | 1,429 | 18.5% |
| Garage & Parking Lot | test | 2025-03-31 | 1,500 | 14.1% |
| Home Improvement Contractor | train | 2023-02-28 | 13,857 | 19.7% |
| Home Improvement Contractor | test | 2025-02-28 | 13,733 | 19.9% |
| Horse Drawn Cab Owner | train | 2024-03-31 | 79 | 19.0% |
| Horse Drawn Cab Owner | test | 2026-03-31 | 72 | 11.1% |
| Pawnbroker | train | 2023-04-30 | 275 | 10.2% |
| Pawnbroker | test | 2025-04-30 | 271 | 12.2% |
| Pedicab Business | train | 2023-11-01 | 94 | 29.8% |
| Pedicab Business | test | 2025-11-01 | 115 | 11.3% |
| Process Serving Agency | train | 2024-02-28 | 118 | 15.3% |
| Process Serving Agency | test | 2026-02-28 | 113 | 10.6% |
| Scrap Metal Processor | train | 2023-06-30 | 71 | 15.5% |
| Scrap Metal Processor | test | 2025-06-30 | 77 | 7.8% |
| Secondhand Dealer - Auto | train | 2023-07-31 | 543 | 24.7% |
| Secondhand Dealer - Auto | test | 2025-07-31 | 495 | 19.6% |
| Secondhand Dealer - General | train | 2023-07-31 | 3,995 | 22.7% |
| Secondhand Dealer - General | test | 2025-07-31 | 3,863 | 20.3% |
| Stoop Line Stand | train | 2024-03-31 | 1,882 | 28.6% |
| Stoop Line Stand | test | 2026-03-31 | 1,962 | 28.5% |
| Tow Truck Company | train | 2024-04-30 | 303 | 14.9% |
| Tow Truck Company | test | 2026-04-30 | 307 | 32.6% |

## Model coefficients (log-odds, training fit)

| Term | Coefficient |
|---|---|
| intercept | -0.798 |
| industry=Dealer In Products For The Disabled | +0.320 |
| industry=Debt Collection Agency | +0.298 |
| industry=Employment Agency | +0.087 |
| industry=Garage & Parking Lot | -0.136 |
| industry=Home Improvement Contractor | -0.040 |
| industry=Horse Drawn Cab Owner | +0.001 |
| industry=Pawnbroker | -0.580 |
| industry=Pedicab Business | +0.454 |
| industry=Process Serving Agency | -0.279 |
| industry=Scrap Metal Processor | -0.337 |
| industry=Secondhand Dealer - Auto | +0.363 |
| industry=Secondhand Dealer - General | +0.189 |
| industry=Stoop Line Stand | +0.399 |
| industry=Tow Truck Company | -0.318 |
| borough=Brooklyn | -0.020 |
| borough=Manhattan | -0.093 |
| borough=Queens | -0.049 |
| borough=Staten Island | -0.235 |
| borough=Unknown | -0.228 |
| years_licensed=4 to 8 | -0.328 |
| years_licensed=8 or more | -0.833 |
| years_licensed=under 2 | -0.045 |
| has_other_license=True | -0.300 |
| has_valid_bbl=True | -0.033 |
