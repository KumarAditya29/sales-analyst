-- BR-South FY26 Q1 (1 Oct to 31 Dec 2025): gross achievement and achievement net of returns later booked against those orders.
, tgt as (select sum(t.target_gross_local) t from targets t join territories x using (territory_code) where x.sub_region = 'BR-South' and t.fiscal_year = 'FY2026' and t.fiscal_quarter = 'Q1'),
sales as (select sum(invoice_amount_local) s from so where sub_region = 'BR-South' and quantity > 0 and order_date between '2025-10-01' and '2025-12-31'),
ord as (select order_id, min(order_date) od, any_value(sub_region) sub_region from so group by 1),
later as (select sum(r.credit_amount_local) r from rt r join ord o on o.order_id = r.original_order_id where o.sub_region = 'BR-South' and o.od between '2025-10-01' and '2025-12-31')
select round(100 * s / t, 1) gross_pct, round(100 * (s - coalesce(r, 0)) / t, 1) net_pct from tgt, sales, later
