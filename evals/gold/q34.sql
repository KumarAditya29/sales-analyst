-- Brazil Feb 2026 in USD. BRL has no published rate on 16, 17, 18 Feb 2026; Finance uses the average of the days that exist in the month.
select round(sum(usd_ord), 0) sales_usd, round(sum(invoice_amount_local), 0) sales_brl from so where region = 'BR' and quantity > 0 and order_date between '2026-02-01' and '2026-02-28'
