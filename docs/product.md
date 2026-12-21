# What this is for

The project started as a question (how long do licensed NYC businesses last?) and three tests.
The tests decide what is worth building. This page lists each candidate use, who it serves, what
the repo has already shown and what it has not, and the smallest piece that ships.

## What the tests settled

- **Survival is overstated unless deletions are handled.** The naive three-year figure is 88.6%;
  corrected for the city deleting old closures, it is 63.4%. That correction is the base of
  everything else.
- **Complaints do not pick who will close** (risk ratio 0.98). Do not build targeting on 311.
- **Ranking licenses before a renewal adds little.** The best model reached 16.2% of lapses by
  contacting the top 10%, against 13.6% by license type. A boosted model did no better.
- **Counting looks good enough to plan with, and the simple count wins.** In one backtest, 2023-24
  forecasting 2025-26, the type's last lapse rate times licenses due was off by 7.2% of lapses, the
  logistic model by 7.4%. Home Improvement Contractor is 54% of those licenses and was off by about
  1%; without it the errors are 13.6% and 13.8%. The bar set for 2027 is 15%. The model is
  calibrated, but it adds nothing at the level a planner needs.

So the value is in when and how many, not in who.

## Candidates

| Use | Who | Decision it serves | Shown | Not shown | Smallest piece |
|---|---|---|---|---|---|
| **Renewal season planner** | a licensing office, a city budget analyst | staffing and fee income per renewal date | renewal calendar for 15 types; one count backtest, 7.2% weighted error, 13.6% without the largest type | 2027 counts, graded from May 2027 (addendum 3) | the planner on the site and `exports/planner/renewal_calendar_2027.csv`, refreshed weekly |
| **Corrected survival data** | researchers, reporters, anyone quoting the open data | which survival figure to cite | the deletion trap and its fix; weekly status history the source does not keep | that anyone uses it | the marts and `history/` as files with a contract |
| **Pre-opening brief** (Scouted) | someone opening a venue | is this place and kind of business a hard start | survival by type and borough, and by 2020 neighborhood, with intervals and a 150-license floor | that a brief changes a decision; Scouted has no clients | the per-neighborhood feed in `exports/scouted/` |
| **Ask the data** (not built) | the same users, in plain questions | any of the above | nothing | everything; it would need a model key CI cannot check | tools over the marts that refuse cells under 150 |
| **Outreach targeting** (do not build) | a licensing office | whom to call first | that it adds little (addendum 1) | | none |

## Why the planner comes first

It is the only use where the forecast is checked against what happens, on dates already in
the calendar, by a rule written before the outcome. The 2027 forecasts were frozen on
2026-12-07, the ledger's hashes are public so it cannot be edited unnoticed, and the grades land from
May 2027. If the simple count stays near its backtest error, the planner is the product; if it
misses badly, that is reported the same way.

## What would make it a product

- **Freshness:** the weekly refresh runs the pull and the build on GitHub. Scoring and grading run
  where the private ledger lives, so until that is automated they are a weekly local step.
- **Contract:** the Scouted feed has one (`docs/scouted-integration.md`); the planner export
  should get the same: columns, types, the 150-license floor, and what a missing count means.
- **Accountability:** the ledger's hashes and the graded results are public, so a user can see how far
  the last forecast was off before trusting the next.
- **Governance:** the site and exports stop at type, borough and neighborhood grain. The
  per-license ledger stays private; only its hashes are published (`docs/governance.md`).
