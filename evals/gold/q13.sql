-- Doc 04 Net sales bridge for Brazil, FY2026, USD at the monthly average rate of the transaction month.
, inv as (select s.*, case when s.currency = 'USD' then s.invoice_amount_local else s.invoice_amount_local / f.r end usd_inv
          from so s left join fxm f on f.currency = s.currency and f.m = date_trunc('month', s.invoice_date)),
cr as (select c.*, d.region, case when c.currency = 'USD' then c.amount_local else c.amount_local / f.r end usd
       from schemes_and_credits c join dist d using (distributor_id)
       left join fxm f on f.currency = c.currency and f.m = date_trunc('month', c.accrual_date)),
b as (
 select 'gross_invoiced' c, sum(usd_inv) v from inv where region = 'BR' and quantity > 0 and invoice_date between '2025-10-01' and '2026-09-30'
 union all select 'negative_invoice_lines', sum(usd_inv) from inv where region = 'BR' and quantity < 0 and invoice_date between '2025-10-01' and '2026-09-30'
 union all select 'returns', -sum(usd) from rt where region = 'BR' and return_date between '2025-10-01' and '2026-09-30'
 union all select 'scheme_credits', -sum(usd) from cr where region = 'BR' and status <> 'Cancelled' and accrual_date between '2025-10-01' and '2026-09-30')
select c component, round(v, 0) usd from b union all select 'net_sales', round(sum(v), 0) from b
