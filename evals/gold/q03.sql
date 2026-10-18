-- Doc 04 return rate: returns credited in the period / gross sales in the same period, USD, global FY2026.
select round(100 * (select sum(usd) from rt where return_date between '2025-10-01' and '2026-09-30')
  / (select sum(usd_ord) from so where quantity > 0 and order_date between '2025-10-01' and '2026-09-30'), 2) finance_return_rate_pct
