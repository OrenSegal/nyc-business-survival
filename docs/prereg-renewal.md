# Pre-registration, addendum 1: who will not renew

Written 2026-12-07 and committed on its own, before any cohort below was built or any
non-renewal rate, model or capture figure was computed. It extends [`prereg.md`](prereg.md); it
does not change Part 1 or Part 2.

## What I had already seen

- Everything in the README and on the site from the same pull: 36-month survival by industry,
  borough, industry by borough and 2020 NTA, and the complaints result. Those use outcomes up
  to 2026-12-07, so they cover the test period below. Nothing published so far is used as an
  input here; the baseline rule is re-derived on training data only.
- A profile of the renewal calendar, done to design this test and not split by any predictor:
  for each license type, the month-day and year of current expiration dates, the share of
  running licenses that share the most common next expiration date, the share expiring more
  than 14 and 27 months after the pull, and the years in which ended licenses expired on that
  month-day. It showed that most types renew on one fixed date (Home Improvement Contractor on
  28 February of odd years, Secondhand Dealer - General on 31 July of odd years, Stoop Line
  Stand on 31 March of even years), and that a license can only end on that date. Tobacco,
  Newsstand, Electronics and Electronic Cigarette licenses are split over more than one date.
- The 36-month figure in Part 1 therefore mixes types that get one renewal in three years with
  types that get two. That is a limit of Part 1 and the reason for this addendum.

## Question

Before a renewal date, the licensing department can contact a fixed share of the licenses due.
Does a model that ranks licenses by their chance of not renewing reach more of the licenses that
will not renew than the simple rule the descriptive analysis suggests (contact the types that
lose the most)?

## Unit and cohorts

- **License types in scope:** premises license types where at least 85% of running licenses
  (status not ended, end date not imputed) share one next expiration date. Types under that, and
  Electronics (renumbered in September 2026, see the README), are out.
- **Renewal dates:** for each type, `d_test` is the latest date on or before 2026-09-30 with the
  type's month-day and a year of the same parity as the type's next expiration year. `d_train`
  is two years earlier. Both are after the truncation date (2022-12-30). `d_test` is at least 68
  days before the pull, so late statuses have time to land. Two years earlier is always a due
  date, whether a type renews yearly or every two years.
- **Cohort at a renewal date d:** premises licenses of that type, issued at least 180 days before
  d, whose current expiration is on or after d and falls on the type's month-day, and whose end
  date is not imputed (the 982 Surrendered, Revoked, Close and Out of Business licenses with no
  real end date are left out of both cohorts, because whether they reached d is unknown).
  A type is dropped if its training cohort has fewer than 50 licenses.
- **Outcome:** not renewed, meaning the license ended with its expiration on d. A license whose
  expiration is still d at the pull but whose status has not ended is unresolved: it is left out
  and the count is reported.

## Features, all as known 90 days before d

License type, borough (missing is its own level), years since first issue at d (under 2, 2 to
4, 4 to 8, 8 or more), whether the same business holds another license that was running 90 days
before d, and whether the license has a valid parcel id. No feature uses a license's current
status or current expiration, since a renewal rewrites both after d. No 311 feature: Part 2
found no signal and 311 is pulled for 2023 only.

## Ranking methods, both fit on training cohorts only

- **Rule:** rank by the training non-renewal rate of the license's type, ties broken by the
  training rate of its borough, then at random with a fixed seed.
- **Model:** logistic regression on the features above, with a small ridge penalty (1e-3) so
  empty cells do not diverge, fit by maximum likelihood with scipy.

## Metric and decision rule

- **Capture at 10%:** contact the top-ranked 10% of all test-cohort licenses, pooled across types.
  The metric is the share of all test non-renewals among those contacted. Random contact
  captures 10% on average.
- **Interval:** 2,000 bootstrap resamples of test licenses, the same resample for both methods,
  for the difference in capture (model minus rule).
- **Calibration of the model on test:** mean predicted minus observed non-renewal within 3
  points, and a calibration slope (logistic regression of the outcome on the model's log-odds)
  between 0.8 and 1.25.
- **Verdicts:**
  1. *Use the model* if model capture is at least 5 points above the rule, the lower end of the
     difference's 95% interval is above 0, and calibration passes.
  2. *Use the type rule* if 1 fails and the rule captures at least 20% (twice random).
  3. *Neither* otherwise: outreach by renewal date with no ranking.
- **Also reported, not tested:** AUC and Brier score for both, capture at 5% and 20%,
  non-renewal rate by type at both dates, the unresolved count, and the model's coefficients.

## Checks fixed in advance

1. A test fails if any feature date is later than d minus 90 days, or a training outcome date is
   on or after the earliest test date of the same type.
2. Counting unresolved licenses as not renewed instead of leaving them out; the verdict is
   reported both ways.

Whatever the numbers say, they get reported.
