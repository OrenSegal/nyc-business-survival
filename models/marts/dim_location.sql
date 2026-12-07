-- Neighborhood grain (borough, 2010 NTA, ZIP, community board, 2020 NTA). No street address or point: those stay in staging.
select distinct
    {{ dbt.hash("loc_borough || '|' || loc_nta || '|' || loc_zip || '|' || loc_community_board || '|' || loc_nta2020") }} as location_key,
    loc_borough             as borough,
    loc_nta                 as nta,
    loc_zip                 as zip,
    loc_community_board     as community_board,
    loc_nta2020             as nta2020,
    loc_nta_name            as nta2020_name
from {{ ref('int_license_spells') }}
