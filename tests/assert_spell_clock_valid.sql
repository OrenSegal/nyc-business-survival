-- Entry before exit, nobody ends before the truncation date, nobody enters before issuance.
select license_nbr
from {{ ref('fct_license_spells') }}
where entry_day < 0
   or exit_day < entry_day
   or (is_event and exit_day <= entry_day)
   or (is_event and end_date <= cast('{{ var("truncation_date") }}' as date))
