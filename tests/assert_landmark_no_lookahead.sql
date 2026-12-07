-- Every license in the landmark cohort was issued before the exposure year and running at the landmark.
select l.license_nbr
from {{ ref('mart_complaint_landmark') }} as l
join {{ ref('fct_license_spells') }} as f on f.license_nbr = l.license_nbr
where f.issue_date > cast('{{ var("exposure_start") }}' as date)
   or f.end_date < cast('{{ var("landmark_date") }}' as date)
