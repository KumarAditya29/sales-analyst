-- Doc 04: credit note to be issued within 30 days of accrual. India, issued credits accrued in FY2026: days from accrual to issue.
select count(*) issued, median(date_diff('day', accrual_date, issue_date)) median_days,
       round(quantile_cont(date_diff('day', accrual_date, issue_date), 0.9), 0) p90_days,
       round(100.0 * count(*) filter (where date_diff('day', accrual_date, issue_date) <= 30) / count(*), 1) pct_within_30
from schemes_and_credits c join dist d using (distributor_id)
where c.status = 'Issued' and d.region = 'IN' and c.accrual_date between '2025-10-01' and '2026-09-30'
