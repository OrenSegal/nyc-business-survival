-- One spell per license: from issuance to its end or to the day the city last updated the file, on a
-- days-since-issuance clock. Not the pull date: pulling the same file later would add survival nobody saw.
-- Entry is delayed to the truncation date for licenses issued before it (left truncation, docs/prereg.md).
with lic as (
    select
        v.*,
        coalesce(m.industry, v.business_category) as industry,
        license_status in ('Expired', 'Failed to Renew', 'Surrendered', 'Revoked', 'Close', 'Out of Business')
            and conv.license_nbr is null as is_event,
        conv.license_nbr is not null as is_category_conversion
    from {{ ref('int_licenses_valid') }} as v
    left join (
        select distinct license_nbr from {{ ref('qa_license_issues') }} where rule = 'closed_by_category_conversion'
    ) as conv on conv.license_nbr = v.license_nbr
    left join {{ ref('industry_map') }} as m on m.business_category = v.business_category
),

flags as (
    select
        license_nbr,
        max(case when rule = 'premises_outside_nyc_or_no_borough' then 1 else 0 end) as no_borough,
        max(case when rule in ('premises_missing_or_invalid_bbl', 'borough_disagrees_with_bbl') then 1 else 0 end) as bad_bbl
    from {{ ref('qa_license_issues') }}
    where action = 'flag'
    group by 1
),

geo as (
    select n.license_nbr, n.nta2020, n.nta_name
    from {{ ref('int_license_nta2020') }} as n
    where not exists (
        select 1 from {{ ref('qa_license_geo_issues') }} as g
        where g.license_nbr = n.license_nbr and g.rule = 'nta_borough_disagrees'
    )
),

dated as (
    select
        lic.*,
        geo.nta2020,
        geo.nta_name,
        case when is_event then least(expiration_date, source_updated_on) else source_updated_on end as end_date,
        case when issue_date > cast('{{ var("truncation_date") }}' as date) then issue_date
             else cast('{{ var("truncation_date") }}' as date) end              as entry_date,
        coalesce(flags.no_borough, 0) = 0 and license_type = 'Premises'           as has_valid_borough,
        coalesce(flags.no_borough, 0) = 0 and coalesce(flags.bad_bbl, 0) = 0
            and license_type = 'Premises'                                         as has_valid_bbl
    from lic
    left join flags on flags.license_nbr = lic.license_nbr
    left join geo on geo.license_nbr = lic.license_nbr
)

select
    license_nbr,
    business_unique_id,
    license_type,
    license_status,
    business_category,
    industry,
    borough,
    nta,
    zip,
    community_board,
    bbl,
    issue_date,
    entry_date,
    end_date,
    is_event,
    is_category_conversion,
    -- Surrendered, Revoked and Close rows often keep a future expiration: the real end is earlier.
    is_event and expiration_date > source_updated_on            as end_date_imputed,
    issue_date <= cast('{{ var("truncation_date") }}' as date)  as is_left_truncated,
    {{ dbt.datediff('issue_date', 'entry_date', 'day') }}       as entry_day,
    {{ dbt.datediff('issue_date', 'end_date', 'day') }}         as exit_day,
    has_valid_borough,
    has_valid_bbl,
    -- Neighborhood labels for dim_location; 'Unknown' instead of null so every fact row has a key.
    case when has_valid_borough then borough else 'Unknown' end                              as loc_borough,
    case when has_valid_borough then coalesce(nta, 'Unknown') else 'Unknown' end             as loc_nta,
    case when has_valid_borough then coalesce(zip, 'Unknown') else 'Unknown' end             as loc_zip,
    case when has_valid_borough then coalesce(community_board, 'Unknown') else 'Unknown' end as loc_community_board,
    case when has_valid_borough then coalesce(nta2020, 'Unknown') else 'Unknown' end         as loc_nta2020,
    case when has_valid_borough then coalesce(nta_name, 'Unknown') else 'Unknown' end        as loc_nta_name,
    pulled_on,
    source_updated_on
from dated
