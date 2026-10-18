-- Receivables at the latest month-end snapshot (31 Aug 2026; no September snapshot) for BR-South distributors.
-- In BRL (the distributors' own currency) and in USD at the August 2026 average rate (Finance M08 states receivables in USD).
select sum(total_outstanding_local) outstanding_brl, sum(overdue_1_30_local + overdue_31_60_local + overdue_61_90_local + overdue_90_plus_local) overdue_brl,
       round(sum(total_outstanding_local / f.r), 0) outstanding_usd
from receivables_aging a join dist d using (distributor_id)
join fxm f on f.currency = a.currency and f.m = date '2026-08-01'
where snapshot_date = date '2026-08-31' and d.sub_region = 'BR-South'
