-- 311 complaints per parcel in the exposure window: one copy per complaint, valid parcels only.
with deduped as (
    select *, row_number() over (partition by unique_key order by created_date) as copy_nbr
    from {{ ref('stg_311__complaints') }}
)

select
    c.bbl,
    sum(case when c.is_business_complaint then 1 else 0 end) as n_business_complaints,
    sum(case when c.is_placebo_complaint then 1 else 0 end)  as n_placebo_complaints
from deduped as c
where c.copy_nbr = 1
  and c.created_date >= cast('{{ var("exposure_start") }}' as date)
  and c.created_date <  cast('{{ var("landmark_date") }}' as date)
  and not exists (
      select 1 from {{ ref('qa_311_issues') }} as q
      where q.unique_key = c.unique_key and q.rule = 'missing_or_invalid_bbl'
  )
group by 1
