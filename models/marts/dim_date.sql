with days as (
    {{ dbt.date_spine("day", "cast('1990-01-01' as date)", "cast('2036-01-01' as date)") }}
)

select
    cast(date_day as date)                  as date_day,
    extract(year from date_day)             as year,
    extract(quarter from date_day)          as quarter,
    extract(month from date_day)            as month
from days
