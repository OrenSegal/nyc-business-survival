-- Every staged license is either a spell or set aside by a 'drop' rule, never both, never neither.
with staged as (select distinct license_nbr from {{ ref('stg_dcwp__licenses') }}),
dropped as (select distinct license_nbr from {{ ref('qa_license_issues') }} where action = 'drop'),
spells as (select license_nbr from {{ ref('fct_license_spells') }})
select s.license_nbr
from staged as s
where (case when s.license_nbr in (select license_nbr from dropped) then 1 else 0 end)
    + (case when s.license_nbr in (select license_nbr from spells) then 1 else 0 end) <> 1
