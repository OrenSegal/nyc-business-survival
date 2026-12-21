-- Warns when the city's file is more than 10 days old: it stopped updating, or the refresh stopped.
-- Checks the source's own date: a new pull of an unchanged file is not new data.
{{ config(severity='warn') }}
select max(source_updated_on) as last_source_update
from {{ ref('stg_dcwp__licenses') }}
having max(source_updated_on) < {{ dbt.dateadd('day', -10, dbt.current_timestamp()) }}
