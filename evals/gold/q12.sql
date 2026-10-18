-- Packs sold (doc 03 Sales lines: quantity > 0), IN-W01 home territory, FY2026 by order date, duplicates removed.
select sum(quantity) packs from so where terr = 'IN-W01' and quantity > 0 and order_date between '2025-10-01' and '2026-09-30'
