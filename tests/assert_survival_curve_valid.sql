-- Survival stays in [0, 1], never rises within a group, and the interval brackets the estimate.
with c as (
    select *, lag(survival) over (partition by group_type, group_name order by day) as prev
    from {{ ref('mart_survival_curve') }}
)
select group_type, group_name, day
from c
where survival < 0 or survival > 1
   or survival > prev + 1e-12
   or (ci_low is not null and (ci_low > survival + 1e-12 or ci_high < survival - 1e-12))
