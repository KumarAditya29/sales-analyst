-- Pending credit notes (status Accrued, doc 04: issue within 30 days of accrual) for IN-W01, ages as at the extract date 2026-09-30.
select count(*) pending, count(*) filter (where date_diff('day', accrual_date, date '2026-09-30') > 30) past_30_days,
       round(sum(amount_local), 0) amount_inr, max(date_diff('day', accrual_date, date '2026-09-30')) oldest_days
from schemes_and_credits where status = 'Accrued' and distributor_id in (select distributor_id from dist where terr = 'IN-W01')
