# Hypotheses to test against the data

Drafted with Claude (claude.ai) from the 7 interviews and the context documents. Nothing here is verified. Each row is a claim someone made (or a gap between claims) that I will test with SQL on `pack/data/warehouse.duckdb`. Interview numbers refer to `pack/context/transcripts/`.

| # | Claim or gap | Source | How to test |
|---|---|---|---|
| H1 | The old bot had "hundreds of users a week" (CDO) vs about 80-90 people out of roughly 100 enabled (BI Lead). | 01, 06, doc 05 | Distinct users per week in `old_bot_usage_log`; status mix (answered, not understood, error, timeout); feedback and comments. |
| H2 | Pilot (India, UK) +62% vs others -45% was caused by the bot. Sales Head says India always grows in kharif. | doc 05, 02 | Compare the same two quarters by region in `sell_in_orders` for 2026, when nobody used the bot. Check whether the comparison mixed currencies. |
| H3 | Brazil South returns were "weather, nobody saw it coming". The distributor says his dealers slowed in Oct-Nov, before the rain failed. | 02, 03, 07 | Returns by month and by original order for BR-S territories; rainfall vs normal in `weather_weekly`; dealer scan trend; timing of orders vs returns. |
| H4 | Quarter-end loading pushes stock into distributors, and some of it returns later. Incentives pay on gross. | 05, 04, 07, doc 03 | Share of orders in the last 2 weeks of each fiscal quarter, by territory; return rate of those orders (join `returns.original_order_id`). |
| H5 | Credit notes: policy is 30 days, "most within a month" (Finance). Distributor says 4 months; TM says some are 6 months old. | 05, 07, 04 | `issue_date - accrual_date` by region and scheme type; credits still Accrued and past 30 days at 30 Sep 2026; disputed amounts in `receivables_aging`. |
| H6 | Brazil data is "basically caught up" (BI Lead) vs Brazil rows stopping at the last successful load (data dictionary). | 06, 03, doc 08 | `table_load_log` by region and table: failures, skipped loads, `max_business_date` vs 29 Sep. |
| H7 | Sales (gross, order date, local currency) and Net sales (invoice date, USD, minus returns and credits) differ enough to change the story. | 02, 05, docs 03/04 | Compute the same region and quarter under both definitions. Quantify the gap per region. |
| H8 | The old bot failed on data traps, not model quality: summed currencies, gross vs net, legacy codes, duplicates, no permissions. | 01, 05, 06 | Count duplicates, negative invoice lines, territory codes not in `territories`, missing FX days, mixed currencies in totals. |
| H9 | A target set from last season misleads after a drought year. | 03 | Targets vs sell-in by territory, FY2025 vs FY2026. |
| H10 | Dealer scans could show sell-out before returns arrive, but only per distributor against itself over time. | 06, 02, doc profile | Scan trend vs sell-in per distributor; enrolment share by region. |
