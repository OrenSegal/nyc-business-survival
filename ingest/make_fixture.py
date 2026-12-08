"""Cut the small sample CI runs on, from the landed parquet. PII is removed before it is written,
because this file is committed to a public repo.

    uv run python ingest/make_fixture.py
"""

import duckdb

LANDING = "data/landing/nyc_open_data"
PII_NULLED = ["business_name", "dba_trade_name", "contact_phone", "address_building",
              "address_street_name", "address_street_name_2", "street3", "unit_type", "apt_suite", "detail"]

HASH_INDIVIDUAL_IDS = """
    update {t} set license_nbr = 'I-' || left(sha256(license_nbr), 12),
                   business_unique_id = 'I-' || left(sha256(business_unique_id), 12)
    where license_type = 'Individual' and license_nbr not like 'I-%'
"""

con = duckdb.connect()
con.sql(f"create table lic as select * from read_parquet('{LANDING}/licenses/*.parquet', union_by_name=true)")
nulls = ", ".join(f"null::varchar as {c}" for c in PII_NULLED if c in con.table("lic").columns)
# Every row that breaks a drop rule, so CI exercises the quarantine, plus a fixed random 3,000.
con.sql(f"""
    create table sample as
    with odd as (
        select license_nbr from lic
        where license_status = 'Voided' or license_creation_date < '1990' or lic_expir_dd > '2036'
           or lic_expir_dd <= license_creation_date
           or license_nbr in (select license_nbr from lic group by 1 having count(*) > 1)
    ),
    rnd as (select license_nbr from lic using sample reservoir(3000 rows) repeatable (42))
    select * exclude ({", ".join(c for c in PII_NULLED if c in con.table("lic").columns)}, latitude, longitude),
           {nulls},
           -- about 1 km of precision: enough to test the bounding-box rule, not enough to find a door
           cast(round(try_cast(latitude as double), 2) as varchar) as latitude,
           cast(round(try_cast(longitude as double), 2) as varchar) as longitude
    from lic
    where license_nbr in (select * from odd) or license_nbr in (select * from rnd)
""")
# An Individual license number joins back to a person's name in the public file: hash it, keeping
# duplicates duplicate so the quarantine rules still fire.
con.sql(HASH_INDIVIDUAL_IDS.format(t="sample"))
con.sql("copy sample to 'fixtures/licenses/sample.parquet' (format parquet)")
con.sql(f"""
    copy (
        select c.* exclude (_dlt_load_id, _dlt_id)
        from read_parquet('{LANDING}/complaints_311/*.parquet', union_by_name=true) c
        where c.bbl in (select bbl from sample) or c.unique_key like '%77'
    ) to 'fixtures/complaints_311/sample.parquet' (format parquet)
""")
# Public boundary file, no PII: copied whole so the spatial join runs in CI.
con.sql(f"copy (select * from read_parquet('{LANDING}/nta2020/*.parquet')) to 'fixtures/nta2020/sample.parquet' (format parquet)")
for t in ("licenses", "complaints_311", "nta2020"):
    print(t, con.sql(f"select count(*) from 'fixtures/{t}/sample.parquet'").fetchall()[0][0])
