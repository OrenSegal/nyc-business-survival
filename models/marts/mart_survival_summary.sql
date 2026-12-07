-- Survival at 12, 36 and 60 months per group, and the pre-registered "high loss" flag at 36 months.
with horizons as (
    select 12 as months union all select 36 union all select 60
),

curve as (
    select * from {{ ref('mart_survival_curve') }}
),

groups as (
    select group_type, group_name, min(first_entry_day) as first_entry_day, max(last_exit_day) as last_exit_day
    from curve group by 1, 2
),

at_horizon as (
    select
        g.group_type,
        g.group_name,
        h.months,
        -- Not estimable when nobody in the group was at risk on the horizon day.
        g.first_entry_day < cast(round(h.months * 30.4375) as integer)
            and g.last_exit_day >= cast(round(h.months * 30.4375) as integer) as is_estimable,
        max(c.day) as last_event_day
    from groups as g
    cross join horizons as h
    left join curve as c
        on c.group_type = g.group_type and c.group_name = g.group_name
       and c.day <= cast(round(h.months * 30.4375) as integer)
    group by 1, 2, 3, 4
),

est as (
    select
        a.group_type,
        a.group_name,
        a.months,
        case when a.is_estimable then coalesce(c.survival, 1.0) end as survival,
        case when a.is_estimable then c.ci_low end  as ci_low,
        case when a.is_estimable then c.ci_high end as ci_high,
        c.n_at_risk               as n_at_risk_last_event
    from at_horizon as a
    left join curve as c
        on c.group_type = a.group_type and c.group_name = a.group_name and c.day = a.last_event_day
),

benchmark as (
    select survival as all_premises_survival
    from est where group_type = 'all' and group_name = 'Premises' and months = 36
)

select
    est.*,
    benchmark.all_premises_survival,
    est.months = 36 and est.group_type in ('industry', 'borough')
        and est.ci_high < benchmark.all_premises_survival as is_high_loss
from est
cross join benchmark
