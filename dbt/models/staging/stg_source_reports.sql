-- One row is one day whose report was loaded.
select
    report_date,
    url,
    sha256,
    row_count,
    loaded_at
from {{ source('baseline', 'source_report') }}
