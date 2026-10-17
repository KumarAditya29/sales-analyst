# Data profile: `pack/data/warehouse.duckdb`

Profiled read-only with the `duckdb` Python package (extract date 30 Sep 2026). Every number below came from a SQL query run against the warehouse in this session; nothing is copied from interviews. "Dedup" means `select distinct *`. "Home territory" means `distributors.territory_code`.

## 1. Tables, rows, date ranges

| Table | Rows | Date range / key facts |
|---|---|---|
| sell_in_orders | 17,061 | order_date 2024-07-01 to 2026-09-29. Only `doc_type` is `INV`. |
| returns | 1,011 | return_date 2024-07-02 to 2026-09-28. credit_note_date runs to **2026-10-14**, after the extract date. |
| schemes_and_credits | 2,856 | accrual_date 2024-07-03 to 2026-08-15. issue_date to 2026-09-29. |
| receivables_aging | 3,223 | 26 month-end snapshots, 2024-07-31 to **2026-08-31**. No September snapshot. |
| targets | 816 | FY2025 and FY2026, 34 territories x 3 categories x 4 quarters x 2 years, plus some. |
| dealer_scans | 57,952 | 118 weeks, 2024-07-01 to 2026-09-28. 531 of 1,066 dealers ever scan. |
| weather_weekly | 4,004 | 34 territories x 118 weeks. |
| fx_rates | 2,900 | 2024-07-01 to 2026-09-29, 5 currencies, no USD rows, no weekends. |
| table_load_log | 1,668 | 2026-07-01 to 2026-09-30. |
| old_bot_usage_log | 9,217 | 2025-03-17 to 2026-09-25, 94 distinct users. |
| dealers 1,066; distributors 127; territories 34; products 29; users_and_roles 100; permission_matrix 36; metric_definitions 10; regions 4 | | Reference tables. No duplicates. |

Region mapping by distributor: BR 4,533 lines, EU 3,256, IN 7,167, NA 2,105.

## 2. Duplicates

| Table | Finding | SQL |
|---|---|---|
| sell_in_orders | **252 exact duplicate rows** (252 `line_id` values appear twice; all copies are identical, so none is a changed re-extract). 1.5% of rows. FY2026 effect on USD sales: about **USD 20.2M overstated** (USD 568.3M with duplicates against 559.9M without; see findings H8). | `select count(*)-count(distinct line_id) from sell_in_orders` and `select count(*) from (select distinct * from sell_in_orders)` |
| returns | **19 exact duplicate rows** (19 return_ids appear twice). | `select count(*)-count(distinct return_id) from returns` |
| all other tables | 0 exact duplicates. | `select count(*)-(select count(*) from (select distinct * from T)) ...` |

## 3. Nulls and blanks (only the columns that have any)

- `dealers.program_joined_date`: 535 null. This matches the dealers who are not in the loyalty programme.
- `distributors.kam_user_id`: 97 of 127 null. Only 30 distributors have a key account manager.
- `schemes_and_credits.issue_date`: 217 null (111 Accrued plus 106 Cancelled).
- `users_and_roles`: region null for 8 users, sub_region null for 31, territory_code null for 37. These are the global, regional and non-territory roles.
- `old_bot_usage_log`: user_territory null 2,936. feedback null 6,073. feedback_comment null 6,910.
- `table_load_log.max_business_date`: 149 null. These are exactly the 149 non-success loads, all Brazil.
- `metric_definitions`: 1 null formula, 2 null currency_rule.
- No nulls in the transaction value columns.

## 4. Territory codes (legacy and malformed)

| Table | Rows | Exact current code | Exact legacy code | Other formats |
|---|---|---|---|---|
| sell_in_orders | 17,061 | 15,763 (92.4%) | 641 (3.8%) | 657 (3.9%) |
| returns | 1,011 | 935 (92.5%) | 41 (4.1%) | 35 (3.5%) |
| schemes_and_credits, receivables_aging, targets, weather_weekly, dealers, users_and_roles, old_bot_usage_log | all | 100% current | 0 | 0 |

- **1,298 sell-in lines (7.6%)** carry a code that is not in `territories.territory_code`. A `GROUP BY territory_code` silently splits or loses them.
- "Other formats" are lowercase (`in-s01`), trailing space (`BR-S01 `), no hyphen (`INN01`, `BRS01`, `EUIT1`) and the legacy codes with no hyphen (`BRSUL02`, `EURO1`).
- Resolution rule that works: map through `upper(trim(code))` against current codes and legacy codes, or simply use the distributor's home territory. The home-territory rule agrees with every line whose code resolves (0 conflicts among resolved lines; 244 lines resolve only via the home territory because of the no-hyphen variants). The data dictionary says all of a distributor's business books to its home territory, so this is the safer rule.
- The booked `territory_code` differs from the home territory on 1,298 sell-in lines. All of that difference is formatting or legacy codes, none of it is a real territory change.
- Legacy codes by region: IN uses state codes (`MP01`, `MHM01`), BR uses `BRSUL01`/`BRCO01`, EU uses country codes (`DEU`, `GBR`), NA uses `US-CBE` style.

SQL: `select count(*) from sell_in_orders where territory_code not in (select territory_code from territories)`.

## 5. Currencies and FX

- Currencies on invoice lines: BRL 4,533; INR 7,167; EUR 2,819; GBP 437; CAD 207; USD 1,898. **Six currencies. EU holds EUR and GBP, NA holds USD and CAD.** Currency always equals the distributor's currency (0 mismatches on sell-in and returns).
- `SUM(invoice_amount_local)` across the warehouse adds six currencies. For FY2026 (order date 1 Oct 2025 to 30 Sep 2026) the naive mixed sum is **9,110.5M** on raw rows against **USD 559.9M** correct (dedup, monthly average rate). A mixed-currency total is about 16 times too high, driven by INR.
- Per region naive sums for FY2026 (millions, mixed): BR 987.8, EU 108.6, IN 7,684.0, NA 179.7.
- **FX gaps.** Weekdays from 2024-07-01 to 2026-09-29 with no rate in any currency: **6**. BRL alone is missing **5 weekdays**: 2025-03-03, 2025-03-04, 2026-02-16, 2026-02-17, 2026-02-18. The other four currencies have 581 days each, BRL 576. No weekend rows.
- **Daily-rate joins break.** 5,103 deduplicated invoice lines (30%) are dated on a weekend. **4,603 non-USD lines have no rate on their invoice date** (BRL 1,468; INR 2,137; EUR 810; GBP 130; CAD 58). A join on `rate_date = invoice_date` drops them. Finance's rule (monthly average of the published rates) avoids this and is what I used. The rate range is plausible (INR 81.05 to 90.60, BRL 5.31 to 5.97), no zero or negative rates.

## 6. Negative invoice lines

- 60 lines with negative `quantity` and negative `invoice_amount_local` (59 distinct orders). All are `doc_type = INV`. Order dates 2024-09-03 to 2026-09-28.
- None sits in an order that also has a positive line, and none is referenced by `returns.original_order_id`. They are standalone lines, not reversals of a known order.
- Value: USD -0.79M after dedup, 0.1M-ish per region per year. Small, but Finance counts them as returns, Sales counts them in Sales.
- No zero-quantity lines. The line amount equals quantity x price x (1 - discount) on every row (0 mismatches over 1 USD). Discounts are 0, 2, 3, 5 or 8 per cent.
- `invoice_date` is never before `order_date`, never more than 30 days after.

## 7. Returns integrity

- 133 returns reference an `original_order_id` that is not in `sell_in_orders`. All have return_date 2024-07-02 to 2025-01-01, so the original order predates the 1 July 2024 start of coverage. They are not corrupt.
- Every other return matches an order with the same product and distributor.
- 8 returns have a `credit_note_date` after 30 Sep 2026 (up to 14 Oct 2026). These are future-dated against the extract date.
- Reasons: Unsold stock end of season 412, Overstock 286, Damaged in transit 124, Quality complaint 98, Near expiry 91 (raw rows).

## 8. Receivables and schemes

- Buckets add up to `total_outstanding_local` on every row (0 mismatches over 1). Disputed never exceeds overdue.
- 1,325 of 3,223 snapshot rows have outstanding above `credit_limit_local`. Not investigated; limit semantics are not defined in the pack.
- schemes_and_credits: Issued 2,639, Accrued 111, Cancelled 106. Status and issue_date are consistent (0 issued without a date, 0 dated and not issued). No issue_date before accrual_date. **All 111 Accrued credits are in BR (14) and IN (97).** NA and EU have none.

## 9. table_load_log by region (1 Jul to 30 Sep 2026)

| Region | Loads | Success | Failed ("schema mismatch on source view") | Skipped ("upstream extract not ready") | Latest `max_business_date` on a success |
|---|---|---|---|---|---|
| NA, EU, IN | 92 per table per region | 100% | 0 | 0 | 2026-09-29 |
| **BR** sell_in_orders | 92 | 55 | 21 | 16 | **2026-09-21** |
| **BR** returns | 92 | 55 | 23 | 14 | **2026-09-21** |
| **BR** schemes_and_credits | 92 | 55 | 19 | 18 | **2026-09-21** |
| **BR** dealer_scans | 92 | 55 | 18 | 19 | **2026-09-21** |
| BR receivables_aging | 3 | 2 | 1 | 0 | 2026-07-31 |
| fx_rates, weather_weekly (GLOBAL) | 92 each | 100% | 0 | 0 | 2026-09-29 |

- Brazil's first non-success load is **2026-08-11** and its last on 2026-09-30. There are 37 distinct days with at least one Brazil failure or skip. 149 non-success Brazil loads in total, 0 elsewhere.
- Brazil's last success was on 2026-09-28 (02:37), but it carried data only to 21 Sep. Brazil's recent successful sell_in loads show the same lag: load of 28 Sep reached 21 Sep, 24 Sep reached 15 Sep, 21 Sep reached 13 Sep, 17 Sep reached 8 Sep. So "success" does not mean "caught up": a successful Brazil load is about 7 to 9 days behind its load date.
- In the tables: BR sell_in `max(order_date)` is **2026-09-20** (invoice 2026-09-21), against 2026-09-28/29 in the other regions. BR dealer scans stop at the week of 2026-09-21.
- Receivables: the latest snapshot is 2026-08-31 for every region. Brazil's September-end snapshot failed.
- Latest `return_date` by region: IN 28 Sep, NA 26 Sep, BR 13 Sep, EU 8 Sep. Returns are naturally lumpy, so those dates are not a load problem on their own.

## 10. Old bot log (context for H1 and H8)

- 9,217 questions, 94 distinct users (all 94 exist in `users_and_roles`; 100 users in total).
- Status: Answered 5,133 (55.7%), Not understood 2,063 (22.4%), Error 1,210 (13.1%), Timeout 811 (8.8%).
- Feedback given on 3,144 questions (34%); 77.4% of those are thumbs-down.

## 11. Cleaning rules I applied for every number in `findings.md`

1. Dedup sell-in and returns with `select distinct *`.
2. Territory = the distributor's home territory.
3. Region = the distributor's region.
4. USD = local / monthly average of `fx_rates` for the transaction month (Finance rule), by invoice currency. USD lines are not converted. Month used: order date for Sales, invoice date for Net sales gross, return date for returns, accrual date for credits.
5. Negative invoice lines: kept in the all-lines tests, but counted as returns in the Net sales bridge.
6. Fiscal quarters match calendar quarters (Q1 = Oct to Dec).
7. Brazil is truncated at 20 to 21 Sep 2026. Any FY2026 Q4 Brazil number is incomplete.

## 12. Trap summary (pointer for the build)

| Trap | Size |
|---|---|
| Exact duplicate sell-in rows | 252 rows, about USD 20M of FY2026 sales |
| Exact duplicate returns | 19 rows |
| Non-current territory codes on sell-in | 1,298 lines, 7.6% |
| Mixed currencies in one table | 6 currencies; naive FY2026 sum is 16x the USD figure |
| Negative invoice lines | 60 |
| Weekend invoice dates with no FX rate | 4,603 non-USD lines |
| Weekdays with no BRL rate | 5 (6 weekdays with no rate for any currency) |
| Brazil load failures | 149 loads, data ends 21 Sep |
| Future-dated credit notes | 8 returns |
| No September receivables snapshot | all regions |
