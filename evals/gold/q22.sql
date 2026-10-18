-- Sales (positive lines, local currency, order date) for the distributors assigned to KAM U079 (distributors.kam_user_id), FY2026.
select sum(invoice_amount_local) sales_brl from so where quantity > 0 and order_date between '2025-10-01' and '2026-09-30'
  and distributor_id in (select distributor_id from distributors where kam_user_id = 'U079')
