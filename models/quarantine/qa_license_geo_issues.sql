-- Geocode checks against the 2020 neighborhoods. Kept apart from qa_license_issues because they
-- need the valid licenses first. All are 'flag': the license keeps its survival record.
with v as (
    select v.license_nbr, v.borough, v.latitude, n.nta2020, n.nta_borough
    from {{ ref('int_licenses_valid') }} as v
    left join {{ ref('int_license_nta2020') }} as n on n.license_nbr = v.license_nbr
    where v.license_type = 'Premises' and v.borough is not null
)

select license_nbr, 'premises_point_missing' as rule, 'flag' as action from v where latitude is null
union all
select license_nbr, 'point_not_in_any_nta', 'flag' from v where latitude is not null and nta2020 is null
union all
select license_nbr, 'nta_borough_disagrees', 'flag' from v where nta2020 is not null and nta_borough <> borough
