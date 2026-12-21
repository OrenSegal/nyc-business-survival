# Scouted feed

Scouted is my pre-opening venue briefing service; it describes NYC neighborhoods by 2020 NTA.
This repo writes one file it can read:
`exports/scouted/neighborhood_business_survival.json`. Nothing here writes to Scouted; loading
the file is a step on the Scouted side.

## Geography

Scouted's neighborhoods come from the 2020 Neighborhood Tabulation Areas (migration 062 in the
Scouted repo). Some Scouted neighborhoods are several NTAs (Harlem is Harlem North plus Harlem
South); the rest are one NTA each, with a slug made from the NTA name.
`ingest/make_scouted_map.py` copies the 23 curated NTA names and the slug rule from that
migration and writes `seeds/scouted_neighborhoods.csv` (262 NTAs, 254 slugs). It fails if a
curated name is missing from the NTA file. Rerun it whenever Scouted changes its curated list.

Each license is placed in an NTA by its own point, then the mart groups by Scouted slug, so a
multi-NTA neighborhood gets one curve from all its licenses rather than an average of curves.

## Contract

```json
{
  "as_of": "2026-11-27",
  "city_id": "nyc",
  "source": "...",
  "method": "...",
  "min_licenses": 150,
  "rows": [
    {"scouted_slug": "allerton", "premises_licenses": 195, "running_now": 130,
     "survival_12m": 0.899, "survival_36m": 0.65,
     "ci_low_36m": 0.5116, "ci_high_36m": 0.7581, "survival_60m": 0.4765}
  ]
}
```

- One row per Scouted neighborhood with at least 150 premises licenses (131 of 254 in the
  2026-12-07 pull). Neighborhoods under that are left out, not estimated.
- Survival values are shares from 0 to 1, rounded to 4 places. A value is `null` when no
  license in the neighborhood was at risk at that age.
- `as_of` is the day the city last updated the license file. The weekly refresh rewrites this file
  when that date moves.

## How Scouted should show it

One line in a neighborhood section, with the interval, for example: "About 65 in 100
DCWP-licensed businesses here still hold their license three years after it was first issued
(51 to 76). City: 63." Intervals in small neighborhoods are wide, so the number should not be
used to rank neighborhoods against each other.

What the number covers: premises licenses issued by DCWP only. Restaurants, bars and food
stores are licensed by other agencies (Health, SLA, Agriculture and Markets) and are not in it.
The mix leans on home improvement contractors (19,222 of 56,612 premises licenses), electronics
stores, tobacco and garage licenses, so a neighborhood's figure partly reflects which license
types are common there. First issue is not opening day, and a license ending is not always a
closure (see the README's limits).

## Not done

- Loading the file into Scouted (a table, or a static import). Scouted is paused; this is
  ready when it resumes.
- A per-category cut inside a neighborhood. Cells would mostly fall under 150 licenses.
