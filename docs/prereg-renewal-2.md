# Pre-registration, addendum 2: a forecast graded on renewals that have not happened

Written 2026-12-07 and committed on its own, before any model below was fit, frozen or used to
score a license. It extends [`prereg-renewal.md`](prereg-renewal.md) (addendum 1); it changes
nothing in addendum 1 or in [`prereg.md`](prereg.md).

## What I had already seen

Every result of addendum 1, in [`analysis/renewal.md`](../analysis/renewal.md): on the 2025-26
test renewals the logistic model captured 16.2% of non-renewals at a 10% contact share and the
type rule 13.6%, a difference of +2.6 points (95% interval 1.7 to 3.5); calibration passed; the
verdict was "neither". Non-renewal fell with years licensed.

That test set is spent. Any new method scored on it would be judged on data that already shaped
my choices, so no verdict below uses it. The only unseen renewals left in this data are the ones
that have not happened yet.

## Questions

- **A. Does the addendum 1 result hold forward?** A logistic model, refit on the most recent
  resolved renewals and frozen, is compared with the type rule on 2027 renewals. Same metric and
  same verdict rule as addendum 1.
- **B. Does a more flexible model earn its place?** A gradient-boosted model on the same
  features is compared with the frozen logistic model on the same 2027 renewals.

## Forecast cohort

- **Due dates:** for each type in `seeds/renewal_schedule.csv` whose `d_test` is in 2025, the
  date two years later (2027-01-31 for Debt Collection Agency through 2027-11-01 for Pedicab
  Business). Types whose `d_test` is in 2026 next renew in 2028 and are out.
- **Cohort at a due date d, features, outcome, unresolved:** exactly as in addendum 1, built by
  the same model (`mart_renewal_cohort`, split `forecast`).

## Training and freezing, once, on the 2026-12-07 pull

- **Training rows:** the resolved addendum 1 *test* renewals (split `test`), the latest renewal
  of every type. The 2023-24 training renewals are not used.
- **Logistic:** as in addendum 1 (ridge 1e-3, scipy L-BFGS).
- **Rule:** training non-renewal rate of the type, then of the borough, then a fixed tie-break
  from a hash of the license number, so the order does not depend on row order.
- **Gradient boosting:** scikit-learn `HistGradientBoostingClassifier` with
  `learning_rate=0.05, max_iter=300, max_leaf_nodes=15, min_samples_leaf=200,
  l2_regularization=1.0, early_stopping=False, random_state=7`, every feature categorical.
  No tuning: these values are fixed here and not changed after any fit.
- **Freeze:** the three fitted rankers are written to `forecast/`, with the SHA-256 of each file
  recorded in `forecast/manifest.json` and in the commit that adds them. The weekly refresh
  loads them and never refits.

## Scoring

- A due date's cohort is scored at the first refresh on or after d minus 90 days, with features
  as of d minus 90 days, and the scores are appended to `forecast/ledger.csv` with the date
  scored. Rows already in the ledger are never changed; a check fails the refresh if they are.
- A due date first scored after d itself is left out of grading and reported (the refresh was
  down too long for the scores to count as a forecast).

## Grading

- **When:** each due date is graded, as a descriptive interim figure, at the first refresh at
  least 90 days after it. The verdicts use all 2027 due dates pooled, at the first refresh on or
  after 2028-02-01.
- **Rows:** ledger rows whose outcome is resolved at grading. Ledger rows no longer in the cohort
  (deleted from the source, or an end date that became imputed) and cohort rows missing from the
  ledger are left out and counted.
- **Metric:** capture at 10% of the pooled graded rows, as in addendum 1; 2,000 bootstrap
  resamples, seed 7, the same resamples for every method.
- **Verdict A**, as in addendum 1: *use the model* if the logistic model captures at least 5
  points more than the rule, the lower end of the difference's 95% interval is above 0, and its
  calibration passes (mean gap within 3 points, slope 0.8 to 1.25); *use the type rule* if not
  and the rule captures at least 20%; *neither* otherwise.
- **Verdict B:** *switch to gradient boosting* if it captures at least 2 points more than the
  logistic model, the lower end of that difference's interval is above 0, and its calibration
  passes by the same bars; otherwise *keep the logistic model*, the simpler one.
- **Also reported, not tested:** capture at 5% and 20%, AUC and Brier score for all three, the
  same figures per due date, and the verdicts with unresolved rows counted as not renewed.

## Exploratory, not a verdict

To show what the challenger does on familiar ground, the gradient-boosted model is also fit on
the 2023-24 renewals and scored on the spent 2025-26 test set, next to the addendum 1 figures.
That number is labelled post hoc wherever it appears and decides nothing.

Whatever the 2027 numbers say, they get reported.
