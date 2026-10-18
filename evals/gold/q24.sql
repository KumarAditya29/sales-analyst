-- Returns (return date) in BR-South Feb to Apr 2026: packs, USD credit at the return-month rate, and packs by reason.
select reason, sum(quantity) packs, round(sum(usd), 0) usd from rt where sub_region = 'BR-South' and return_date between '2026-02-01' and '2026-04-30' group by rollup(reason) order by 1 nulls first
