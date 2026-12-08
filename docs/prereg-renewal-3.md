# Pre-registration, addendum 3: how many will lapse, per renewal date

Written 2026-12-08 and committed on its own, before any 2027 count below was computed or shown.
It adds a count forecast to the 2027 forecast of [addendum 2](prereg-renewal-2.md) and changes
nothing in addenda 1 or 2.

## Why counts

Ranking failed its bars (addendum 1), but the logistic model passed calibration. A licensing office
plans renewal staffing and fee income by how many licenses will lapse on each date, not by who. So
the question becomes whether a count forecast is good enough to plan with, and which forecaster to
use.

## What I had already seen

An exploratory backtest on the spent addendum 1 split (fit on 2023-24, compared with 2025-26
actuals, 15 types). Per-type lapse counts from three forecasters:

| Forecaster | Mean absolute error, licenses | Weighted error (sum of absolute errors / lapses) |
|---|---|---|
| Logistic model, sum of probabilities | 26.4 | 7.4% |
| Type's last-renewal rate times licenses due ("naive") | 25.7 | 7.2% |
| City-wide rate times licenses due | 50.7 | 14.2% |

The model did not beat the naive rate. Across the 15 types, the ratio of actual to naive count had
a 10th percentile of 0.536 and a 90th of 1.153 (range 0.379 to 2.193).

## Forecasts, from the frozen files only

For each 2027 due date in the ledger, over the ledger rows graded under addendum 2:

- **Naive:** the type's 2025-26 non-renewal rate, as frozen in `forecast/logistic_rule.json`
  (`ind_rate`), times the number of graded rows.
- **Model:** the sum of the frozen logistic probabilities (`p_logistic`) over those rows.
- **80% interval** on the naive count: the naive count times 0.536 and 1.153, the backtest
  percentiles above. It reflects how much a type's rate moved between two renewals; a binomial
  interval would ignore that and be far too narrow.

The forecasts published before grading use all scored rows of a due date, the same way.

## Grading, at the addendum 2 verdict date (first refresh on or after 2028-02-01)

- **Which forecaster to plan with:** the one with the lower weighted error over all graded 2027
  dates. The model is chosen only if its weighted error is at least 1 point lower; otherwise the
  naive rate, the simpler one.
- **Is it good enough to plan with:** yes if the chosen forecaster's weighted error is 15% or less
  (about twice the backtest's).
- **Interval:** report how many of the graded dates fall inside their 80% interval. No verdict
  rides on it; with about ten dates it is a check, not a test.

Whatever the numbers say, they get reported.
