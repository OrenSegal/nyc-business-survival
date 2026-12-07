-- docs/prereg-renewal.md check 1: features are dated 90 days before the renewal, and every
-- training renewal of a type comes before its test renewal.
select license_nbr, industry, split, due_date
from {{ ref('mart_renewal_cohort') }} as r
where r.features_as_of > {{ dbt.dateadd('day', -90, 'r.due_date') }}
   or (r.split = 'train' and r.due_date >= (
        select min(t.due_date) from {{ ref('mart_renewal_cohort') }} as t
        where t.split = 'test' and t.industry = r.industry))
