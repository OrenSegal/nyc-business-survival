-- Warns when the newest pull is more than 10 days old: the scheduled refresh has stopped.
{{ config(severity='warn') }}
select max(pulled_on) as last_pull
from {{ ref('stg_dcwp__licenses') }}
having max(pulled_on) < {{ dbt.dateadd('day', -10, dbt.current_timestamp()) }}
