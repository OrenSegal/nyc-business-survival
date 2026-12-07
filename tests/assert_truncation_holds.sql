-- The source keeps only licenses that ended after about the truncation date (docs/prereg.md).
-- Every survival figure enters licenses at that date. If the city starts deleting more history,
-- the earliest real end date moves forward and the figures would silently inflate: fail instead,
-- and move var('truncation_date') after checking.
select min(end_date) as earliest_real_end
from {{ ref('int_license_spells') }}
where is_event and not end_date_imputed
having min(end_date) > {{ dbt.dateadd('day', 31, "cast('" ~ var('truncation_date') ~ "' as date)") }}
