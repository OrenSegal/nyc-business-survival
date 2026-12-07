-- Each premises license placed in a 2020 neighborhood by its point. The file's own NTA codes are
-- the 2010 vintage; Scouted and current city reporting use 2020, so the point decides.
with nta as (
    select nta2020, nta_name, borough, {{ geom_from_geojson('geom_geojson') }} as geom
    from {{ ref('stg_dcp__nta2020') }}
),

pts as (
    select license_nbr, latitude, longitude
    from {{ ref('int_licenses_valid') }}
    where license_type = 'Premises' and latitude is not null and longitude is not null
)

select pts.license_nbr, nta.nta2020, nta.nta_name, nta.borough as nta_borough
from pts
join nta on {{ point_in('nta.geom', 'pts.longitude', 'pts.latitude') }}
