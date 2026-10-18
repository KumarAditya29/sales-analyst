-- Doc 03 Return rate (M05): packs returned from a season's orders / packs sold in that season. Season = main sell-in window
-- (regions.main_sell_in_months: Brazil Jul to Oct). BR-South orders placed 1 Jul to 31 Oct 2025; returns found by original_order_id.
, ord as (select order_id, min(order_date) od, any_value(sub_region) sub_region from so group by 1),
sold as (select sum(quantity) q from so where sub_region = 'BR-South' and quantity > 0 and order_date between '2025-07-01' and '2025-10-31'),
ret as (select sum(r.quantity) q from rt r join ord o on o.order_id = r.original_order_id where o.sub_region = 'BR-South' and o.od between '2025-07-01' and '2025-10-31')
select ret.q returned_packs, sold.q sold_packs, round(100.0 * ret.q / sold.q, 2) seasonal_return_rate_pct from ret, sold
