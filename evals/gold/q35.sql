-- BR-South, September 2026 (Brazil's data stops at 21 Sep 2026), BRL.
select sum(invoice_amount_local) sales_brl, max(order_date) last_order_date from so where sub_region = 'BR-South' and quantity > 0 and order_date between '2026-09-01' and '2026-09-30'
