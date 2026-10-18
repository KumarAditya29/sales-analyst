-- Receivables at the latest month-end snapshot (31 Aug 2026; no September snapshot) for BR-South distributors, BRL.
select sum(total_outstanding_local) outstanding_brl, sum(overdue_1_30_local + overdue_31_60_local + overdue_61_90_local + overdue_90_plus_local) overdue_brl
from receivables_aging a join dist d using (distributor_id)
where snapshot_date = date '2026-08-31' and d.sub_region = 'BR-South'
