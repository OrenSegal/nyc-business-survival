-- Licenses that pass every 'drop' rule. Still carries PII; the snapshot tracks this table.
select s.*
from {{ ref('stg_dcwp__licenses') }} as s
where not exists (
    select 1 from {{ ref('qa_license_issues') }} as q
    where q.license_nbr = s.license_nbr and q.action = 'drop'
)
