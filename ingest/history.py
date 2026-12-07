"""Keep the status snapshot across fresh CI runners. The snapshot is the only place real end
dates accrue, so it is saved as parquet and committed by the refresh workflow (premises
licenses only; Individual history stays in the local database).

    uv run python ingest/history.py restore   # before dbt build
    uv run python ingest/history.py save      # after dbt build
"""

import os
import sys
from pathlib import Path

import duckdb

DB = os.environ.get("DUCKDB_PATH", "survival.duckdb")
FILE = Path("history/license_status.parquet")
TABLE = "main_snapshots.snap_license_status"

con = duckdb.connect(DB)
if sys.argv[1:] == ["restore"]:
    if FILE.exists():
        con.sql("create schema if not exists main_snapshots")
        con.sql(f"create or replace table {TABLE} as select * from read_parquet('{FILE}')")
        print("restored", con.sql(f"select count(*) from {TABLE}").fetchall()[0][0], "rows")
    else:
        print("no history yet; the snapshot starts today")
elif sys.argv[1:] == ["save"]:
    FILE.parent.mkdir(exist_ok=True)
    # Premises only: an Individual license number joins to a person's name in the public file, and a
    # committed history would keep that person's revocation after the city deletes it.
    con.sql(f"""copy (select * from {TABLE} where license_nbr in
                (select license_nbr from main_staging.stg_dcwp__licenses where license_type = 'Premises')
              order by license_nbr, dbt_valid_from) to '{FILE}' (format parquet)""")
    print("saved", con.sql(f"select count(*) from '{FILE}'").fetchall()[0][0], "rows")
else:
    sys.exit(__doc__)
