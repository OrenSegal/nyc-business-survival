-- One row per license row and rule it breaks. action = 'drop' rows leave every analysis;
-- action = 'flag' rows stay in survival by industry but leave anything that needs a location.
with src as (
    select *, count(*) over (partition by license_nbr) as n_same_nbr
    from {{ ref('stg_dcwp__licenses') }}
),

rules as (
    select license_nbr, 'duplicate_license_nbr' as rule, 'drop' as action, n_same_nbr > 1 as broken from src
    union all
    select license_nbr, 'voided_never_valid', 'drop', license_status = 'Voided' from src
    union all
    -- 1900-12-31 is a placeholder; DCWP licensing records start in the 1990s.
    select license_nbr, 'issue_date_missing_or_placeholder', 'drop',
           issue_date is null or issue_date < cast('1990-01-01' as date) from src
    union all
    select license_nbr, 'expiration_missing_or_far_future', 'drop',
           expiration_date is null or expiration_date > cast('2035-12-31' as date) from src
    union all
    select license_nbr, 'issue_after_source_date', 'drop', issue_date > source_updated_on from src
    union all
    select license_nbr, 'ended_on_or_before_issue', 'drop',
           license_status in ('Expired', 'Failed to Renew', 'Surrendered', 'Revoked', 'Close', 'Out of Business')
           and expiration_date <= issue_date from src
    union all
    -- The source deleted closures before the truncation date, so a survivor of that purge is suspect.
    select license_nbr, 'ended_before_truncation_date', 'drop',
           license_status in ('Expired', 'Failed to Renew', 'Surrendered', 'Revoked', 'Close', 'Out of Business')
           and expiration_date <= cast('{{ var("truncation_date") }}' as date) from src
    union all
    -- Found after the pre-registration: when DCWP merged categories it closed the old license and
    -- issued a new one to the same business. That is a renumbering, not a closure (README, deviations).
    select s.license_nbr, 'closed_by_category_conversion', 'flag',
           s.license_status = 'Close' and exists (
               select 1
               from src as n
               join {{ ref('industry_map') }} as m_new on m_new.business_category = n.business_category
               join {{ ref('industry_map') }} as m_old on m_old.industry = m_new.industry
               where m_old.business_category = s.business_category
                 and n.business_unique_id = s.business_unique_id
                 and n.license_nbr <> s.license_nbr
                 and n.issue_date > s.issue_date
                 -- a renumbering, not a lapse: the new license was issued while the old one was still valid
                 and n.issue_date <= s.expiration_date
                 and n.license_status in ('Active', 'Ready for Renewal')
           ) from src as s
    union all
    select license_nbr, 'premises_outside_nyc_or_no_borough', 'flag',
           license_type = 'Premises' and borough is null from src
    union all
    select license_nbr, 'premises_missing_or_invalid_bbl', 'flag',
           license_type = 'Premises' and borough is not null
           and not coalesce(length(bbl) = 10 and substr(bbl, 1, 1) in ('1', '2', '3', '4', '5') and substr(bbl, 7, 4) <> '0000', false)
           from src
    union all
    -- BBL's first digit is the borough; a mismatch means the geocode or the address is wrong.
    select license_nbr, 'borough_disagrees_with_bbl', 'flag',
           borough is not null and length(bbl) = 10
           and substr(bbl, 1, 1) <> case borough when 'Manhattan' then '1' when 'Bronx' then '2'
                                                 when 'Brooklyn' then '3' when 'Queens' then '4'
                                                 when 'Staten Island' then '5' end from src
    union all
    select license_nbr, 'point_outside_nyc', 'flag',
           borough is not null and latitude is not null
           and not (latitude between 40.47 and 40.93 and longitude between -74.27 and -73.68) from src
)

select license_nbr, rule, action
from rules
where broken
