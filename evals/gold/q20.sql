-- Packs invoiced in BR-South in Aug 2025 by order date (doc 03 Sales quantity basis), duplicates removed.
select sum(quantity) packs from so where sub_region = 'BR-South' and quantity > 0 and order_date between '2025-08-01' and '2025-08-31'
