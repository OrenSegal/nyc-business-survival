-- 311 rows set aside: repeated keys (overlapping pulls) and locations that cannot be matched to a parcel.
with src as (
    select *, row_number() over (partition by unique_key order by created_date) as copy_nbr
    from {{ ref('stg_311__complaints') }}
)

select unique_key, copy_nbr, 'duplicate_unique_key' as rule from src where copy_nbr > 1
union all
select unique_key, copy_nbr, 'missing_or_invalid_bbl' from src
where copy_nbr = 1
  and not coalesce(length(bbl) = 10 and substr(bbl, 1, 1) in ('1', '2', '3', '4', '5') and substr(bbl, 7, 4) <> '0000', false)
