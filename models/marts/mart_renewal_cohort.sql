-- Renewal cohorts for docs/prereg-renewal.md (train, test) and docs/prereg-renewal-2.md (forecast).
-- One row per license and renewal date.
-- Features are as known 90 days before the renewal date; the outcome is the renewal itself.
with lic as (
    select s.license_nbr, s.business_unique_id, s.industry, s.borough, s.issue_date, s.end_date,
           s.is_event, s.end_date_imputed, s.has_valid_bbl, v.expiration_date as expiry
    from {{ ref('int_license_spells') }} as s
    join {{ ref('int_license_status') }} as v on v.license_nbr = s.license_nbr
    where s.license_type = 'Premises'
),

-- Types and dates are pinned in seeds/renewal_schedule.csv: the addendum's rule applied to the
-- 2026-12-07 pull. Recomputing them each week would change the test's scope as renewals post.
dates as (
    select industry, 'test' as split, cast(d_test as date) as due_date from {{ ref('renewal_schedule') }}
    union all
    select industry, 'train', cast(d_train as date) from {{ ref('renewal_schedule') }}
    union all
    -- docs/prereg-renewal-2.md: the next renewal after a 2025 test date, not yet happened at the pull
    select industry, 'forecast', cast({{ dbt.dateadd('year', 2, 'cast(d_test as date)') }} as date)
    from {{ ref('renewal_schedule') }}
    where year(cast(d_test as date)) = 2025
),

cohort as (
    select d.split, d.due_date, l.*,
           {{ dbt.dateadd('day', -90, 'd.due_date') }} as features_as_of
    from dates as d
    join lic as l
      on l.industry = d.industry
     and l.issue_date <= {{ dbt.dateadd('day', -180, 'd.due_date') }}
     and l.expiry >= d.due_date
     and month(l.expiry) = month(d.due_date) and day(l.expiry) = day(d.due_date)
     and not l.end_date_imputed
),

other_running as (
    -- another license of the same business running 90 days before the renewal date
    select distinct c.license_nbr, c.due_date
    from cohort as c
    join {{ ref('int_license_spells') }} as o
      on o.business_unique_id = c.business_unique_id
     and o.license_nbr <> c.license_nbr
     and o.issue_date <= c.features_as_of
     -- A running license's end_date is only the censor date, which can fall before features_as_of.
     and (not o.is_event or o.end_date_imputed or o.end_date > c.features_as_of)
)

select
    c.license_nbr,
    c.industry,
    c.split,
    c.due_date,
    cast(c.features_as_of as date)                                   as features_as_of,
    coalesce(c.borough, 'Unknown')                                   as borough,
    case when {{ dbt.datediff('c.issue_date', 'c.due_date', 'day') }} < 730 then 'under 2'
         when {{ dbt.datediff('c.issue_date', 'c.due_date', 'day') }} < 1461 then '2 to 4'
         when {{ dbt.datediff('c.issue_date', 'c.due_date', 'day') }} < 2922 then '4 to 8'
         else '8 or more' end                                        as years_licensed,
    o.license_nbr is not null                                        as has_other_license,
    c.has_valid_bbl,
    -- null = expiration still on the due date but status not ended: unresolved
    case when c.expiry = c.due_date and c.is_event then true
         when c.expiry = c.due_date then null
         else false end                                              as not_renewed
from cohort as c
left join other_running as o on o.license_nbr = c.license_nbr and o.due_date = c.due_date
where c.industry in (
    select industry from cohort where split = 'train' group by 1 having count(*) >= 50
)
