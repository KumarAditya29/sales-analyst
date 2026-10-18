-- Doc 03 Target achievement for NA-C01 (TM U014), FY26 Q1 = Oct to Dec 2025, per currency of the target rows.
, t as (select currency, sum(target_gross_local) tg from targets where territory_code = 'NA-C01' and fiscal_year = 'FY2026' and fiscal_quarter = 'Q1' group by 1),
s as (select currency, sum(invoice_amount_local) sl from so where terr = 'NA-C01' and quantity > 0 and order_date between '2025-10-01' and '2025-12-31' group by 1)
select t.currency, round(100 * coalesce(sl, 0) / tg, 1) achievement_pct from t left join s using (currency)
