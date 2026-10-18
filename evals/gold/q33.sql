-- Sales (positive lines, order date, INR) for TM U043's territory IN-W02, FY2025. 34 de-duplicated lines carry a non-current territory code
-- (state codes like MHM01 or no-hyphen forms); the dictionary books everything to the distributor's home territory.
select round(sum(invoice_amount_local), 2) sales_inr,
       (select count(*) from (select distinct * from sell_in_orders) s join distributors d using (distributor_id)
        where d.territory_code = 'IN-W02' and s.territory_code <> 'IN-W02' and s.order_date between '2024-10-01' and '2025-09-30') lines_with_other_code,
       round((select sum(invoice_amount_local) from sell_in_orders where territory_code = 'IN-W02' and quantity > 0 and order_date between '2024-10-01' and '2025-09-30'), 2) naive_by_code_inr
from so where terr = 'IN-W02' and quantity > 0 and order_date between '2024-10-01' and '2025-09-30'
