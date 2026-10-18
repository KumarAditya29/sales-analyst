-- BR-South FY2026: Sales (BRL, M01) and Net sales (USD, doc 04).
, inv as (select s.*, case when s.currency = 'USD' then s.invoice_amount_local else s.invoice_amount_local / f.r end usd_inv from so s left join fxm f on f.currency = s.currency and f.m = date_trunc('month', s.invoice_date)),
cr as (select c.*, d.sub_region, case when c.currency = 'USD' then c.amount_local else c.amount_local / f.r end usd from schemes_and_credits c join dist d using (distributor_id) left join fxm f on f.currency = c.currency and f.m = date_trunc('month', c.accrual_date))
select (select round(sum(invoice_amount_local), 0) from so where sub_region = 'BR-South' and quantity > 0 and order_date between '2025-10-01' and '2026-09-30') sales_brl,
       round((select sum(usd_inv) from inv where sub_region = 'BR-South' and invoice_date between '2025-10-01' and '2026-09-30')
           - (select sum(usd) from rt where sub_region = 'BR-South' and return_date between '2025-10-01' and '2026-09-30')
           - (select sum(usd) from cr where sub_region = 'BR-South' and status <> 'Cancelled' and accrual_date between '2025-10-01' and '2026-09-30'), 0) net_sales_usd
