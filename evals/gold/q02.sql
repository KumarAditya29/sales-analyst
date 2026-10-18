-- Doc 03 Sales (positive lines, order date, USD at order-month average rate) and doc 04 Net sales (invoice date; minus returns by
-- return date, scheme credits by accrual date excluding Cancelled, negative invoice lines as returns). Global, FY2026 = 1 Oct 2025 to 30 Sep 2026.
, inv as (select s.*, case when s.currency = 'USD' then s.invoice_amount_local else s.invoice_amount_local / f.r end usd_inv
          from so s left join fxm f on f.currency = s.currency and f.m = date_trunc('month', s.invoice_date)),
cr as (select c.*, d.region, d.sub_region, case when c.currency = 'USD' then c.amount_local else c.amount_local / f.r end usd
       from schemes_and_credits c join dist d using (distributor_id)
       left join fxm f on f.currency = c.currency and f.m = date_trunc('month', c.accrual_date))
select
  (select round(sum(usd_ord), 0) from so where quantity > 0 and order_date between '2025-10-01' and '2026-09-30') sales_usd,
  (select sum(usd_inv) from inv where quantity > 0 and invoice_date between '2025-10-01' and '2026-09-30')
  + (select sum(usd_inv) from inv where quantity < 0 and invoice_date between '2025-10-01' and '2026-09-30')
  - (select sum(usd) from rt where return_date between '2025-10-01' and '2026-09-30')
  - (select sum(usd) from cr where status <> 'Cancelled' and accrual_date between '2025-10-01' and '2026-09-30') net_sales_usd
