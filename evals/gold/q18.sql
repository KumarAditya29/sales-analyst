-- Pending credit notes (status Accrued) at the extract date, all regions: count and USD at the accrual-month rate.
select count(*) pending, round(sum(case when c.currency = 'USD' then amount_local else amount_local / f.r end), 0) usd
from schemes_and_credits c left join fxm f on f.currency = c.currency and f.m = date_trunc('month', c.accrual_date) where c.status = 'Accrued'
