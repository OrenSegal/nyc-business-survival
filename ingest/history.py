"""Keep the status snapshot across fresh CI runners, and refuse to snapshot a bad pull.
The snapshot is the only place real end dates and deletions accrue, so it is saved as parquet
and committed by the refresh workflow (premises licenses only; Individual history stays in the
local database).

    uv run python ingest/history.py guard     # after ingest, before dbt build
    uv run python ingest/history.py moved     # prints moved=true or false: has the city's file changed?
    uv run python ingest/history.py restore   # before dbt build
    uv run python ingest/history.py save      # after dbt build
    uv run python ingest/history.py --check   # self-check only (CI)
"""

import csv
import datetime
import os
import sys
from pathlib import Path

import duckdb

DB = os.environ.get("DUCKDB_PATH", "survival.duckdb")
LANDING = os.environ.get("LANDING_PATH", "data/landing/nyc_open_data")
FILE = Path("history/license_status.parquet")
STATS = Path("history/pull_stats.csv")
TABLE = "main_snapshots.snap_license_status"
# A partial pull (a Socrata 503 mid-page) would otherwise be snapshotted as mass deletions.
MIN_RATIO = 0.97


def landed_rows(con) -> int:
    return con.sql(f"select count(*) from read_parquet('{LANDING}/licenses/*.parquet')").fetchall()[0][0]


def source_date(con) -> str:
    return con.sql(f"select max(source_updated_on) from read_parquet('{LANDING}/licenses/*.parquet')").fetchall()[0][0]


def moved(prev: dict | None, source: str) -> bool:
    """False when this pull is the same city file as the last one saved: nothing new to publish."""
    return prev is None or prev["source_updated_on"] != source


def last_stats() -> dict | None:
    if not STATS.exists():
        return None
    rows = list(csv.DictReader(STATS.open()))
    return rows[-1] if rows else None


cmd = sys.argv[1:]
if cmd == ["guard"]:
    con = duckdb.connect()
    n, prev = landed_rows(con), last_stats()
    if prev and n < MIN_RATIO * int(prev["license_rows"]):
        sys.exit(f"license pull has {n} rows, under {MIN_RATIO:.0%} of {prev['license_rows']} on "
                 f"{prev['pulled_on']}: not building or snapshotting. Rerun the ingest.")
    print(f"license pull: {n} rows (last: {prev['license_rows'] if prev else 'none'})")
elif cmd == ["moved"]:
    print(f"moved={str(moved(last_stats(), source_date(duckdb.connect()))).lower()}")
elif cmd == ["--check"]:
    last = {"source_updated_on": "2026-11-27"}
    assert moved(None, "2026-11-27") and moved(last, "2026-12-04") and not moved(last, "2026-11-27")
    print("history: self-check passed")
elif cmd == ["restore"]:
    con = duckdb.connect(DB)
    if FILE.exists():
        con.sql("create schema if not exists main_snapshots")
        con.sql(f"create or replace table {TABLE} as select * from read_parquet('{FILE}')")
        print("restored", con.sql(f"select count(*) from {TABLE}").fetchall()[0][0], "rows")
    else:
        print("no history yet; the snapshot starts today")
elif cmd == ["save"]:
    con = duckdb.connect(DB)
    FILE.parent.mkdir(exist_ok=True)
    # Premises only: an Individual license number joins to a person's name in the public file, and a
    # committed history would keep that person's revocation after the city deletes it.
    con.sql(f"""copy (select * from {TABLE} where license_type = 'Premises'
              order by license_nbr, dbt_valid_from) to '{FILE}' (format parquet)""")
    saved, deleted = con.sql(f"""select count(*), count(*) filter (where dbt_is_deleted = 'True')
                                 from '{FILE}'""").fetchall()[0]
    new = not STATS.exists()
    with STATS.open("a", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["pulled_on", "license_rows", "history_rows", "deleted_rows", "source_updated_on"])
        w.writerow([datetime.date.today().isoformat(), landed_rows(con), saved, deleted, source_date(con)])
    print("saved", saved, "rows,", deleted, "deletion records")
else:
    sys.exit(__doc__)
