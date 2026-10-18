-- Gold prelude: cleaning rules from notes/data-profile.md section 11, written on the raw tables.
-- Independent of backend/app/semantic/*.yaml (never opened while writing this).
fxm as (  -- monthly average local-per-USD, Finance rule
  select currency, date_trunc('month', rate_date) m, avg(local_per_usd) r from fx_rates group by 1, 2
),
dist as (
  select d.distributor_id, d.distributor_name, d.territory_code terr, d.currency dcur, d.kam_user_id,
         t.region_code region, t.sub_region
  from distributors d join territories t on t.territory_code = d.territory_code
),
so as (   -- sell-in: exact duplicates removed, home territory, USD at order-month rate
  select s.*, d.terr, d.region, d.sub_region,
         case when s.currency = 'USD' then s.invoice_amount_local
              else s.invoice_amount_local / f.r end usd_ord
  from (select distinct * from sell_in_orders) s
  join dist d using (distributor_id)
  left join fxm f on f.currency = s.currency and f.m = date_trunc('month', s.order_date)
),
rt as (   -- returns: exact duplicates removed, home territory, USD at return-month rate
  select r.*, d.terr, d.region, d.sub_region,
         case when r.currency = 'USD' then r.credit_amount_local
              else r.credit_amount_local / f.r end usd
  from (select distinct * from returns) r
  join dist d using (distributor_id)
  left join fxm f on f.currency = r.currency and f.m = date_trunc('month', r.return_date)
)
