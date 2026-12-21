"""Pull DCWP licenses and a slice of 311 from NYC Open Data into parquet with dlt.

Runs outside Databricks (Free Edition limits outbound internet). Output lands in
data/landing/nyc_open_data/<table>/*.parquet; dbt reads it there on DuckDB, and the same
folder is copied to a Unity Catalog volume for Databricks (see README).

    uv run python ingest/socrata.py                    # licenses + 311 for 2023
    uv run python ingest/socrata.py --only licenses
    uv run python ingest/socrata.py --start 2023-01-01 --end 2024-01-01

Set SOCRATA_APP_TOKEN to get higher rate limits (optional).
"""

import argparse
import datetime as dt
import json
import os
from pathlib import Path
from zoneinfo import ZoneInfo

import dlt
from dlt.sources.helpers import requests  # retries with backoff on 429/5xx

BASE = "https://data.cityofnewyork.us/resource"
META = "https://data.cityofnewyork.us/api/views"
PAGE = 50_000
# Complaint types about what a business does, plus HEAT/HOT WATER as the placebo (docs/prereg.md).
COMPLAINT_TYPES = [
    "Noise - Commercial",
    "Consumer Complaint",
    "Food Establishment",
    "Food Poisoning",
    "HEAT/HOT WATER",
]
COLS_311 = "unique_key,created_date,complaint_type,descriptor,location_type,incident_zip,borough,bbl"


def pages(dataset: str, params: dict):
    headers = {"X-App-Token": os.environ["SOCRATA_APP_TOKEN"]} if os.getenv("SOCRATA_APP_TOKEN") else {}
    offset = 0
    while True:
        r = requests.get(f"{BASE}/{dataset}.json", params={**params, "$limit": PAGE, "$offset": offset}, headers=headers, timeout=300)
        r.raise_for_status()
        rows = r.json()
        if not rows:
            return
        yield rows
        offset += len(rows)


def rows_updated_on(dataset: str) -> str:
    """The New York day the city last changed any row of the dataset: nothing after it is known."""
    r = requests.get(f"{META}/{dataset}.json", timeout=60)
    r.raise_for_status()
    return dt.datetime.fromtimestamp(r.json()["rowsUpdatedAt"], ZoneInfo("America/New_York")).date().isoformat()


# Dates stay text: dlt would otherwise parse them as UTC timestamps, and a local-timezone cast to date shifts them a day.
@dlt.resource(name="licenses", write_disposition="replace", columns={c: {"data_type": "text"} for c in ("license_creation_date", "lic_expir_dd")})
def licenses(pulled_on: str):
    # The source is a current snapshot, so each pull replaces the last; history accrues in the dbt snapshot.
    source_updated_on = rows_updated_on("w7w3-xahh")  # read first: an update mid-pull must not postdate the rows
    for rows in pages("w7w3-xahh", {"$order": "license_nbr"}):
        yield [{**row, "pulled_on": pulled_on, "source_updated_on": source_updated_on} for row in rows]


@dlt.resource(name="nta2020", write_disposition="replace")
def nta2020():
    # 2020 Neighborhood Tabulation Areas, the same 262 polygons Scouted keys neighborhoods on.
    # Geometry stays GeoJSON text so both warehouses parse it with their own spatial functions.
    for rows in pages("9nt8-h7nd", {"$order": "nta2020"}):
        yield [{k: row.get(k) for k in ("nta2020", "ntaname", "boroname", "ntatype", "cdta2020")}
               | {"geom_geojson": json.dumps(row["the_geom"])} for row in rows]


@dlt.resource(name="complaints_311", write_disposition="append", primary_key="unique_key", columns={"created_date": {"data_type": "text"}})
def complaints_311(
    end: str,
    created=dlt.sources.incremental("created_date", initial_value="2023-01-01T00:00:00.000"),
):
    types = ",".join(f"'{t}'" for t in COMPLAINT_TYPES)
    where = f"created_date >= '{created.last_value}' AND created_date < '{end}' AND complaint_type in ({types})"
    yield from pages("erm2-nwe9", {"$select": COLS_311, "$where": where, "$order": "created_date,unique_key"})


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--start", default="2023-01-01")
    p.add_argument("--end", default="2024-01-01")
    p.add_argument("--only", choices=["licenses", "nta2020", "complaints_311"])
    a = p.parse_args()

    root = Path(__file__).resolve().parents[1]
    # Pipeline state inside the checkout, not ~/.dlt: otherwise a second clone reuses the first
    # one's destination path and incremental cursor, and writes into the other checkout.
    pipeline = dlt.pipeline(
        pipeline_name="nyc_business_survival",
        pipelines_dir=str(root / "data" / ".dlt_pipelines"),
        destination=dlt.destinations.filesystem(bucket_url=str(root / "data" / "landing")),
        dataset_name="nyc_open_data",
    )
    if a.only in (None, "licenses"):
        print(pipeline.run(licenses(dt.date.today().isoformat()), loader_file_format="parquet"))
    if a.only in (None, "nta2020"):
        print(pipeline.run(nta2020(), loader_file_format="parquet"))
    if a.only in (None, "complaints_311"):
        # One load per month: small offsets, and the incremental cursor is saved after each month,
        # so a rerun after a Socrata 503 resumes where it stopped instead of starting over.
        month = dt.date.fromisoformat(a.start)
        stop = dt.date.fromisoformat(a.end)
        while month < stop:
            nxt = min((month.replace(day=1) + dt.timedelta(days=32)).replace(day=1), stop)
            created = dlt.sources.incremental("created_date", initial_value=f"{a.start}T00:00:00.000")
            pipeline.run(complaints_311(f"{nxt}T00:00:00.000", created=created), loader_file_format="parquet")
            print(month, pipeline.last_trace.last_normalize_info.row_counts.get("complaints_311", 0), "rows")
            month = nxt


if __name__ == "__main__":
    main()
