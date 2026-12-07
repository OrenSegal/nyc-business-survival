"""Write seeds/scouted_neighborhoods.csv: every 2020 NTA mapped to the Scouted neighborhood slug
it belongs to, using the same rules as Scouted's migration 062 (curated rows that union several
NTAs, then a slug rule for the rest). Rerun if Scouted changes its curated list.

    uv run python ingest/make_scouted_map.py
"""

import csv
import re

import duckdb

# Copied from Scouted supabase/migrations/062_official_neighborhood_boundaries.sql (NYC rows).
CURATED = {
    "Bushwick (East)": "bushwick", "Bushwick (West)": "bushwick",
    "Chelsea-Hudson Yards": "chelsea", "Downtown Brooklyn-DUMBO-Boerum Hill": "dumbo",
    "East Village": "east-village", "Greenpoint": "greenpoint",
    "Harlem (North)": "harlem", "Harlem (South)": "harlem", "Lower East Side": "lower-east-side",
    "Midtown-Times Square": "midtown", "East Midtown-Turtle Bay": "midtown",
    "Midtown South-Flatiron-Union Square": "midtown", "Park Slope": "park-slope",
    "SoHo-Little Italy-Hudson Square": "soho", "Tribeca-Civic Center": "tribeca",
    "Upper East Side-Carnegie Hill": "upper-east-side",
    "Upper East Side-Lenox Hill-Roosevelt Island": "upper-east-side",
    "Upper East Side-Yorkville": "upper-east-side", "Upper West Side (Central)": "upper-west-side",
    "Upper West Side-Lincoln Square": "upper-west-side",
    "Upper West Side-Manhattan Valley": "upper-west-side", "West Village": "west-village",
    "Williamsburg": "williamsburg",
}


def slug(name: str) -> str:
    # trim(both '-' from lower(regexp_replace(replace(name, '''', ''), '[^A-Za-z0-9]+', '-', 'g')))
    return re.sub(r"[^A-Za-z0-9]+", "-", name.replace("'", "")).lower().strip("-")


rows = duckdb.sql("select nta2020, ntaname from read_parquet('data/landing/nyc_open_data/nta2020/*.parquet') order by 1").fetchall()
names = {n for _, n in rows}
missing = set(CURATED) - names
assert not missing, f"curated names not in the NTA file: {missing}"
with open("seeds/scouted_neighborhoods.csv", "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["nta2020", "nta_name", "scouted_slug", "is_curated"])
    for code, name in rows:
        w.writerow([code, name, CURATED.get(name, slug(name)), name in CURATED])
print(len(rows), "NTAs,", len({CURATED.get(n, slug(n)) for _, n in rows}), "Scouted neighborhoods")
