-- Status and dates only, no PII: the one table whose history is kept and published (snapshots/).
select license_nbr, license_type, license_status, issue_date, expiration_date, pulled_on
from {{ ref('int_licenses_valid') }}
