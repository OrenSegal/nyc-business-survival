-- One row per row in the DCWP Issued Licenses file. Types and names only; nothing is dropped here.
select
    license_nbr,
    business_unique_id,
    trim(business_category)                     as business_category,
    license_type,
    license_status,
    {{ to_date('license_creation_date') }}      as issue_date,
    {{ to_date('lic_expir_dd') }}               as expiration_date,
    license_creation_date                       as issue_date_raw,
    lic_expir_dd                                as expiration_date_raw,
    case when address_borough in ('Manhattan', 'Brooklyn', 'Queens', 'Bronx', 'Staten Island')
         then address_borough end               as borough,
    address_borough                             as borough_raw,
    address_zip                                 as zip,
    nta,
    community_board,
    bbl,
    try_cast(latitude as {{ dbt.type_float() }})  as latitude,
    try_cast(longitude as {{ dbt.type_float() }}) as longitude,
    -- PII: kept only in this restricted schema, never carried past staging (docs/governance.md).
    business_name,
    dba_trade_name,
    contact_phone,
    address_building,
    address_street_name,
    apt_suite,
    {{ to_date('pulled_on') }}                  as pulled_on
from {{ landing('licenses') }}
