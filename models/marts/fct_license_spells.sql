-- Grain: one license. Survival facts on a days-since-issuance clock, keyed to the dimensions.
select
    license_nbr,
    {{ dbt.hash('business_unique_id') }}   as business_key,
    {{ dbt.hash('industry') }}             as industry_key,
    {{ dbt.hash("loc_borough || '|' || loc_nta || '|' || loc_zip || '|' || loc_community_board || '|' || loc_nta2020") }} as location_key,
    issue_date,
    entry_date,
    end_date,
    license_type,
    license_status,
    is_event,
    is_category_conversion,
    end_date_imputed,
    is_left_truncated,
    entry_day,
    exit_day,
    has_valid_borough,
    has_valid_bbl
from {{ ref('int_license_spells') }}
