-- Landmark cohort for the complaints question (docs/prereg.md, part 2). One row per license.
-- Complaints are counted in the year before the landmark, the outcome in the two years after.
select
    s.license_nbr,
    s.industry,
    s.borough,
    s.industry || ' | ' || s.borough                         as stratum,
    coalesce(c.n_business_complaints, 0)                     as n_business_complaints,
    coalesce(c.n_placebo_complaints, 0)                      as n_placebo_complaints,
    coalesce(c.n_business_complaints, 0) > 0                 as is_exposed,
    coalesce(c.n_placebo_complaints, 0) > 0                  as is_placebo_exposed,
    s.is_event and s.end_date < cast('{{ var("outcome_end") }}' as date) as ended_in_window,
    s.end_date_imputed
from {{ ref('int_license_spells') }} as s
left join {{ ref('int_bbl_complaints') }} as c on c.bbl = s.bbl
where s.license_type = 'Premises'
  and s.has_valid_bbl
  and s.issue_date <= cast('{{ var("exposure_start") }}' as date)
  -- still running on the landmark date
  and s.end_date >= cast('{{ var("landmark_date") }}' as date)
