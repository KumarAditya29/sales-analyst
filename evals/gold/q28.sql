-- Doc 04 return rate, Brazil FY2026 (USD). Returns by return date over gross sales (positive lines, order date).
select round(100 * (select sum(usd) from rt where region = 'BR' and return_date between '2025-10-01' and '2026-09-30')
  / (select sum(usd_ord) from so where region = 'BR' and quantity > 0 and order_date between '2025-10-01' and '2026-09-30'), 2) finance_return_rate_pct
