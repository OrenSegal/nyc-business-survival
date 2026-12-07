-- 2020 Neighborhood Tabulation Areas (data.cityofnewyork.us/d/9nt8-h7nd): 262 polygons covering the city.
select
    nta2020,
    ntaname       as nta_name,
    boroname      as borough,
    ntatype       as nta_type,
    cdta2020,
    geom_geojson
from {{ landing('nta2020') }}
