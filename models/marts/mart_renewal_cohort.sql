-- Renewal cohorts for docs/prereg-renewal.md. One row per license and renewal date (train or test).
-- Features are as known 90 days before the renewal date; the outcome is the renewal itself.
with lic as (
    select s.license_nbr, s.business_unique_id, s.industry, s.borough, s.issue_date, s.end_date,
           s.is_event, s.end_date_imputed, s.has_valid_bbl, v.expiration_date as expiry
    from {{ ref('int_license_spells') }} as s
    join {{ ref('int_license_status') }} as v on v.license_nbr = s.license_nbr
    where s.license_type = 'Premises'
),

-- Each type's most common next expiration among running licenses, and the share on it.
phase as (
    select industry, expiry as next_due, count(*) as n_on_date,
           sum(count(*)) over (partition by industry) as n_running,
           row_number() over (partition by industry order by count(*) desc, expiry) as rnk
    from lic
    where not is_event and not end_date_imputed
    group by industry, expiry
),

types as (
    select industry, next_due,
           -- latest date on the type's month-day, same year parity, on or before the cutoff
           case when make_date(2026 - (2026 - year(next_due)) % 2, month(next_due), day(next_due))
                     <= cast('{{ var("renewal_test_cutoff") }}' as date)
                then make_date(2026 - (2026 - year(next_due)) % 2, month(next_due), day(next_due))
                else make_date(2024 - (2026 - year(next_due)) % 2, month(next_due), day(next_due))
           end as d_test
    from phase
    where rnk = 1
      and n_on_date >= {{ var('renewal_min_phase_share') }} * n_running
      and industry <> 'Electronics'   -- renumbered in 2026-09 (README, deviation)
),

dates as (
    select industry, 'test' as split, d_test as due_date from types
    union all
    select industry, 'train', make_date(year(d_test) - 2, month(d_test), day(d_test)) from types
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
     and o.end_date > c.features_as_of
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
