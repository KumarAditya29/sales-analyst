-- M07 Sell-through (doc 08 data dictionary / loyalty): packs scanned by enrolled dealers / packs sold in (positive lines) to their
-- distributors. BR-South, scans by week_start month, sell-in by order month. Aug 2025 to Feb 2026 and the same months a year earlier.
, sc as (select date_trunc('month', s.week_start) m, sum(s.packs_scanned) scans
         from dealer_scans s join dealers dl using (dealer_id) join dist d on d.distributor_id = dl.distributor_id
         where dl.in_loyalty_program = 'Y' and d.sub_region = 'BR-South' group by 1),
pk as (select date_trunc('month', order_date) m, sum(quantity) packs from so where sub_region = 'BR-South' and quantity > 0 group by 1)
select strftime(c.m, '%Y-%m') mon, round(sc.scans / pk.packs, 2) ratio, round(py_sc.scans / py_pk.packs, 2) ratio_year_earlier
from (select unnest(generate_series(date '2025-08-01', date '2026-02-01', interval 1 month))::date m) c
join sc on sc.m = c.m join pk on pk.m = c.m
join sc py_sc on py_sc.m = c.m - interval 1 year join pk py_pk on py_pk.m = c.m - interval 1 year order by 1
