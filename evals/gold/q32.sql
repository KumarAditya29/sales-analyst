-- India (the region with the most exact duplicate re-extract rows: 101 line_ids) Sales FY2025 = 1 Oct 2024 to 30 Sep 2025, INR, order date.
-- naive_sum_inr is what SUM over the raw table gives (duplicates counted twice).
select round((select sum(invoice_amount_local) from so where region = 'IN' and quantity > 0 and order_date between '2024-10-01' and '2025-09-30'), 2) sales_inr,
       round((select sum(s.invoice_amount_local) from sell_in_orders s join distributors d using (distributor_id) join territories t on t.territory_code = d.territory_code
              where t.region_code = 'IN' and s.quantity > 0 and s.order_date between '2024-10-01' and '2025-09-30'), 2) naive_sum_inr
