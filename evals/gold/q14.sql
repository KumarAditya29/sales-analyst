-- Doc 04 / M08 Overdue: buckets past due, USD at the snapshot month's average rate, Brazil, snapshot 31 Aug 2026.
select round(sum((overdue_1_30_local + overdue_31_60_local + overdue_61_90_local + overdue_90_plus_local) / f.r), 0) overdue_usd,
       round(sum(overdue_1_30_local / f.r), 0) b1_30, round(sum(overdue_31_60_local / f.r), 0) b31_60,
       round(sum(overdue_61_90_local / f.r), 0) b61_90, round(sum(overdue_90_plus_local / f.r), 0) b90_plus
from receivables_aging a join dist d using (distributor_id)
join fxm f on f.currency = a.currency and f.m = date '2026-08-01'
where a.snapshot_date = date '2026-08-31' and d.region = 'BR'
