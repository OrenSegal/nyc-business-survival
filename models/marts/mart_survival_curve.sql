-- Kaplan-Meier survival with delayed entry, in plain SQL, for several groupings at once.
-- A license is at risk on day t when entry_day < t <= exit_day (the same rule as lifelines' entry=).
-- Intervals: Greenwood variance on the log(-log) scale, as lifelines reports them.
with spells as (
    select f.*, i.industry, l.borough, l.nta2020
    from {{ ref('fct_license_spells') }} as f
    join {{ ref('dim_industry') }} as i on i.industry_key = f.industry_key
    join {{ ref('dim_location') }} as l on l.location_key = f.location_key
),

big_industries as (
    select industry from spells where license_type = 'Premises'
    group by industry having count(*) >= {{ var('min_industry_licenses') }}
),

grouped as (
    select 'all' as group_type, license_type as group_name, entry_day, exit_day, is_event from spells
    union all
    select 'industry', s.industry, entry_day, exit_day, is_event
    from spells as s join big_industries as b on b.industry = s.industry
    where s.license_type = 'Premises'
    union all
    select 'borough', borough, entry_day, exit_day, is_event from spells
    where license_type = 'Premises' and has_valid_borough
    union all
    -- Industry within borough: the outreach segments in the decision view.
    select 'industry_borough', s.industry || ' | ' || s.borough, entry_day, exit_day, is_event
    from spells as s
    where s.license_type = 'Premises' and s.has_valid_borough
      and s.industry || ' | ' || s.borough in (
          select industry || ' | ' || borough from spells
          where license_type = 'Premises' and has_valid_borough
          group by industry, borough having count(*) >= {{ var('min_segment_licenses') }}
      )
    union all
    -- 2020 neighborhoods with enough licenses for a stable curve (the map and the Scouted export).
    select 'nta2020', s.nta2020, entry_day, exit_day, is_event
    from spells as s
    where s.license_type = 'Premises' and s.nta2020 <> 'Unknown'
      and s.nta2020 in (
          select nta2020 from spells where license_type = 'Premises'
          group by nta2020 having count(*) >= {{ var('min_nta_licenses') }}
      )
    union all
    -- Scouted neighborhoods: curated ones pool several NTAs, so this is its own curve, not an average.
    select 'scouted_neighborhood', m.scouted_slug, entry_day, exit_day, is_event
    from spells as s
    join {{ ref('scouted_neighborhoods') }} as m on m.nta2020 = s.nta2020
    where s.license_type = 'Premises'
      and m.scouted_slug in (
          select m2.scouted_slug from spells as s2
          join {{ ref('scouted_neighborhoods') }} as m2 on m2.nta2020 = s2.nta2020
          where s2.license_type = 'Premises'
          group by m2.scouted_slug having count(*) >= {{ var('min_nta_licenses') }}
      )
    union all
    -- Issue-year cohorts. Years before the truncation date are conditional on lasting into 2023.
    select 'issue_year', cast(extract(year from issue_date) as {{ dbt.type_string() }}), entry_day, exit_day, is_event
    from spells where license_type = 'Premises'
),

steps as (
    select group_type, group_name, entry_day as t, 1 as n_in, 0 as n_out, 0 as n_events from grouped
    union all
    select group_type, group_name, exit_day, 0, 1, case when is_event then 1 else 0 end from grouped
),

by_day as (
    select group_type, group_name, t, sum(n_in) as n_in, sum(n_out) as n_out, sum(n_events) as n_events
    from steps
    group by 1, 2, 3
),

risk as (
    select
        *,
        -- entered strictly before t, minus left strictly before t
        coalesce(sum(n_in - n_out) over (
            partition by group_type, group_name order by t
            rows between unbounded preceding and 1 preceding), 0) as n_at_risk,
        -- the window of days this group can say anything about
        min(case when n_in > 0 then t end) over (partition by group_type, group_name) as first_entry_day,
        max(t) over (partition by group_type, group_name) as last_exit_day
    from by_day
),

km as (
    select
        group_type,
        group_name,
        t as day,
        first_entry_day,
        last_exit_day,
        n_at_risk,
        n_events,
        sum(case when n_events < n_at_risk
                 then ln(1 - cast(n_events as double) / n_at_risk) else 0 end)
            over (partition by group_type, group_name order by t rows unbounded preceding) as log_s,
        max(case when n_events >= n_at_risk then 1 else 0 end)
            over (partition by group_type, group_name order by t rows unbounded preceding) as hit_zero,
        sum(case when n_events < n_at_risk
                 then cast(n_events as double) / (cast(n_at_risk as double) * (n_at_risk - n_events)) else 0 end)
            over (partition by group_type, group_name order by t rows unbounded preceding) as greenwood
    from risk
    where n_events > 0
)

select
    group_type,
    group_name,
    day,
    first_entry_day,
    last_exit_day,
    cast(n_at_risk as bigint) as n_at_risk,
    cast(n_events as bigint)  as n_events,
    -- Rounded to 12 places: exp(sum(ln)) is off in the last bit, and adapters differ there.
    round(case when hit_zero = 1 then 0 else exp(log_s) end, 12) as survival,
    -- log(-log) interval: S ** exp(-+ z * sqrt(greenwood) / log S); undefined at S = 1 or 0
    round(case when hit_zero = 1 or log_s = 0 then null
         else power(exp(log_s), exp(1.959964 * sqrt(greenwood) / abs(log_s))) end, 12) as ci_low,
    round(case when hit_zero = 1 or log_s = 0 then null
         else power(exp(log_s), exp(-1.959964 * sqrt(greenwood) / abs(log_s))) end, 12) as ci_high
from km
