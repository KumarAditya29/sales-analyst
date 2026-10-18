-- Doc 03 Target achievement (Sales / target, same territory and quarter): BR-South, FY25 Q4 = 1 Jul to 30 Sep 2025, BRL.
-- Net = the same sales minus returns booked later against orders placed in that quarter (returns.original_order_id).
, tgt as (select sum(t.target_gross_local) t from targets t join territories x using (territory_code)
          where x.sub_region = 'BR-South' and t.fiscal_year = 'FY2025' and t.fiscal_quarter = 'Q4'),
sales as (select sum(invoice_amount_local) s from so where sub_region = 'BR-South' and quantity > 0
          and order_date between '2025-07-01' and '2025-09-30'),
ord as (select order_id, min(order_date) od, any_value(sub_region) sub_region from so group by 1),
later as (select sum(r.credit_amount_local) r from rt r join ord o on o.order_id = r.original_order_id
          where o.sub_region = 'BR-South' and o.od between '2025-07-01' and '2025-09-30')
select round(100 * s / t, 1) gross_pct, round(100 * (s - coalesce(r, 0)) / t, 1) net_pct from tgt, sales, later
