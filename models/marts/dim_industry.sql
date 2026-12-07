select
    {{ dbt.hash('industry') }}              as industry_key,
    industry,
    count(distinct business_category)       as n_source_categories
from {{ ref('int_license_spells') }}
group by industry
