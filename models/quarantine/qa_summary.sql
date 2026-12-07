-- How many rows each rule caught. The README quotes this table.
select 'licenses' as source, rule, action, count(*) as rows_caught
from {{ ref('qa_license_issues') }}
group by 1, 2, 3
union all
select 'licenses', rule, action, count(*)
from {{ ref('qa_license_geo_issues') }}
group by 1, 2, 3
union all
select '311', rule, 'drop', count(*)
from {{ ref('qa_311_issues') }}
group by 1, 2, 3
