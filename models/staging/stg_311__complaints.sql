-- 311 service requests of the five types the ingest pulls (business complaints plus the placebo).
select
    unique_key,
    {{ to_date('created_date') }}        as created_date,
    complaint_type,
    complaint_type in ('Noise - Commercial', 'Consumer Complaint', 'Food Establishment', 'Food Poisoning')
                                         as is_business_complaint,
    complaint_type = 'HEAT/HOT WATER'    as is_placebo_complaint,
    location_type,
    borough,
    incident_zip                         as zip,
    bbl
from {{ landing('complaints_311') }}
