# Pre-registration

Written and committed before any survival curve was computed and before license outcomes
were joined to 311 complaints. The git history shows this file landing before
`analysis/results.md` exists.

## What I had already seen

From one full download of the license file on 2026-12-07 and one week of 311 rows:

- 74,928 license rows, 74,927 distinct license numbers, 66,515 distinct business ids.
- Counts by status (Active 27,295, Expired 20,664, Ready for Renewal 20,036, Surrendered 3,216,
  Failed to Renew 1,113, Close 1,014, Voided 644, Revoked 573, Suspended 312, Out of Business 61).
- Rows by issuance year, and the share of each issuance year still active. That share is
  0.69 for 2010 and 0.45 for 2022, which is backwards for a full history.
- Ended licenses by expiration year: almost none before 2022. So the city keeps only licenses
  that were still alive on or after about 2022-12-31. Anything that closed earlier is gone.
- Bad values: issuance dates of 1900-12-31, expirations in 2056 and 2100, 54 ended licenses
  that expire before they were issued, 27,847 rows without a parcel id (BBL).
- Nearly all rows without a borough are Individual licenses (a person, not a premises).
- "Electronics" is a new category from 2026-09-02, replacing "Electronics Store" and
  "Electronic & Home Appliance Service Dealer".
- Which 311 complaint types are filed at commercial locations, from one week in May 2023.

I have not computed survival by industry or borough, and I have not looked at complaints
next to any license outcome.

## Question

How long do licensed NYC businesses keep their license, by industry and borough, and do
311 complaints about a business's location predict that it stops? The use: deciding which
license holders the city's licensing department (DCWP) should reach out to before renewal.

## Population and definitions

- **Unit:** one license (license number). A business can hold several licenses in different
  categories; a business-level version is a sensitivity check.
- **Primary population:** Premises licenses at a New York City address. Individual licenses
  (tow truck drivers, sightseeing guides, pedicab drivers) are reported once, overall.
- **Start:** initial issuance date.
- **End (event):** status Expired, Failed to Renew, Surrendered, Revoked, Close or Out of
  Business. Event date is the expiration date, capped at the pull date. Surrendered, Revoked
  and Close rows often carry a future expiration, so for them the true end is earlier than the
  date I use. That biases survival up for those rows; a sensitivity check drops them.
- **Still running (censored at the pull date):** Active, Ready for Renewal, Suspended.
- **Excluded:** Voided (never a valid license), and rows the quarantine models set aside.
- **Truncation date:** 2022-12-31. Licenses that ended before it were deleted from the
  source, so every license enters the risk set at the later of its issuance date and
  2022-12-31 (delayed entry, also called left truncation). Survival for licenses issued
  before 2023 is therefore conditional on having lasted into 2023, and the curves say so.
- **Industry:** business category, with the three electronics categories merged into one.

## Part 1: survival by industry and borough

- **Metric:** share of licenses still running 36 months after issuance, from a
  Kaplan-Meier estimate with delayed entry, with a 95% interval (Greenwood). 12 and 60
  months are reported as well.
- **Groups:** every industry with at least 300 Premises licenses, and each of the five
  boroughs.
- **Decision rule:** an industry or borough counts as "high loss" when the upper end of its
  95% interval for 36-month survival is below the figure for all Premises licenses.
  High-loss groups are the ones I would recommend for pre-renewal outreach.
- **Cross-check:** the same estimates from the Python `lifelines` library (with `entry=`)
  must match the SQL version to within 0.001 at 12, 36 and 60 months, or the SQL is wrong.

## Part 2: do complaints predict closure

A landmark design, so that complaints are counted before the outcome and never after it.

- **Landmark:** 2024-01-01, after the truncation date, so the cohort is not affected by the
  deleted history.
- **Cohort:** Premises licenses with a valid BBL, issued on or before 2023-01-01 and still
  running on 2024-01-01.
- **Exposure:** at least one 311 complaint of type Noise - Commercial, Consumer Complaint,
  Food Establishment or Food Poisoning at the same BBL during calendar 2023.
- **Outcome:** the license ended (as defined above) with an event date before 2026-01-01.
- **Effect measure:** risk ratio of ending, exposed against unexposed, Mantel-Haenszel
  pooled across strata of industry by borough, with a 95% interval (Greenland-Robins).
- **Placebo exposure:** at least one HEAT/HOT WATER complaint at the same BBL in 2023. That
  is a landlord problem in a residential building, not something the business does. If it
  predicts closure about as well as the business complaints do, the signal is the building
  or block, not the business.
- **Decision rule:** recommend using business complaints as an outreach signal only if all
  three hold:
  1. the risk ratio is at least 1.25,
  2. the lower end of its 95% interval is above 1.0,
  3. the placebo's excess risk (its risk ratio minus 1) is less than half the main excess.

  If 2 fails: no evidence that complaints predict closure. If 1 fails but 2 holds: a real
  but small difference, not worth targeting on. If 3 fails: cannot separate the business
  from its building or neighborhood.
- **Also reported, not tested:** a dose split (0, 1-2, 3 or more complaints).

## Checks fixed in advance

1. Business level: a business ends when all its licenses have ended. Same 36-month metric.
2. Without the Surrendered, Revoked, Close and Out of Business rows whose expiration is
   after the pull date (the ones with no real end date).
3. Every quarantine rule reports how many rows it set aside, and the README shows them.

Whatever the numbers say, they get reported.
