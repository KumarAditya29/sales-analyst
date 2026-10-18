-- Total receivables outstanding at 31 Aug 2026, all regions, USD at the August 2026 average rate.
select round(sum(case when a.currency = 'USD' then total_outstanding_local else total_outstanding_local / f.r end), 0) outstanding_usd
from receivables_aging a left join fxm f on f.currency = a.currency and f.m = date '2026-08-01' where a.snapshot_date = date '2026-08-31'
