-- One row per DCWP business id. No names or contacts.
select
    {{ dbt.hash('business_unique_id') }}                     as business_key,
    business_unique_id,
    min(license_type)                                        as license_type,
    count(*)                                                 as n_licenses,
    min(issue_date)                                          as first_issue_date,
    sum(case when is_event then 0 else 1 end) > 0            as has_running_license
from {{ ref('int_license_spells') }}
group by business_unique_id
