-- Doc 04: disputed = a distributor withholds payment against a pending credit. 31 Aug 2026, USD at August rate.
select count(distinct distributor_id) filter (where disputed_local > 0) distributors,
       round(sum(case when a.currency = 'USD' then disputed_local else disputed_local / f.r end), 0) disputed_usd
from receivables_aging a left join fxm f on f.currency = a.currency and f.m = date '2026-08-01' where a.snapshot_date = date '2026-08-31'
