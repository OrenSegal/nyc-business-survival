-- Neighborhood grain (borough, NTA, ZIP, community board). No street address or point: those stay in staging.
select distinct
    {{ dbt.hash("loc_borough || '|' || loc_nta || '|' || loc_zip || '|' || loc_community_board") }} as location_key,
    loc_borough             as borough,
    loc_nta                 as nta,
    loc_zip                 as zip,
    loc_community_board     as community_board
from {{ ref('int_license_spells') }}
