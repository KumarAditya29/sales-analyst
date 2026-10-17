# Findings: hypotheses H1 to H8 tested against the warehouse

Warehouse: `pack/data/warehouse.duckdb`, read-only, extract date 30 Sep 2026. Interview quotes are from `pack/context/transcripts/`. Every number is from SQL run in this session. Table profile and cleaning rules are in `notes/data-profile.md`. H9 and H10 from `hypotheses-to-test.md` were not requested and are not tested here.

This file does not choose the core problem. The last section lists what the evidence shows per theme and what is still open, so you can make the call.

## Verdicts at a glance

| # | Claim | Verdict | One line |
|---|---|---|---|
| H1 | Old bot had "hundreds of users a week" (CDO) vs 80 to 90 (BI Lead) | **Refuted for the CDO, confirmed for the BI Lead** | Peak was 89 distinct users in a week. Hundreds of *questions* a week is true. By Jul to Sep 2026 only 11 users a month remain. |
| H2 | Pilot +62% vs others -45% was caused by the bot | **Refuted as a causal claim** | The same two quarters in 2026 give +64.5% vs -46.9%. It is seasonality, as the Sales Head said. |
| H3 | Brazil South returns were weather, nobody saw it coming | **Partly** | The drought is real and the returns are huge. But dealer scans were already -36% to -60% year on year in four weeks of Sep 2025, before the rain failed on 3 Nov, while sell-in was up 51% to 55%. |
| H4 | Quarter-end loading pushes stock that later returns | **Partly** | No quarter-end spike in general. One clear case: Brazil South, FY2025 Q4, with 28% of the quarter's packs in the last 14 days. Those orders did not return more than the rest of the quarter. |
| H5 | Credit notes: policy 30 days, "most within a month" (Finance) vs 4 months (distributor) vs 6 months (TM) | **Partly** | Only 23.5% are issued within 30 days overall. India median is 77 days, other regions 33 to 34. The distributor's own territory (BR-S01) does not show 4 months, but BR-S02 and BR-C04 do. 111 credits are still pending, oldest 180 days. |
| H6 | Brazil "basically caught up" (BI Lead) vs rows stop at the last good load | **Refuted** | 149 failed or skipped Brazil loads, the latest on 30 Sep. Brazil data ends 20 to 21 Sep. Even Brazil's "successful" loads trail by 7 to 9 days. |
| H7 | Sales and Net sales differ enough to change the story | **Confirmed** | FY2026 gap is 9.3% overall, 13.9% in Brazil, and 29% to 35% in Brazil in the two quarters of the returns. |
| H8 | Old bot failed on data traps, not model quality | **Partly** | Every trap exists and is large. But 52% of thumbs-down and 44% of all questions point at understanding, speed and errors, not data. |

## Method (shared by every query below)

Views used in the SQL (defined once, referenced by name):

```sql
create temp view si as select distinct * from sell_in_orders;                       -- dedup
create temp view si_c as select s.*, d.territory_code home_terr, d.region_code region
  from si s join distributors d using(distributor_id);                              -- home territory and region
create temp view fxm as select date_trunc('month',rate_date)::date m, currency, avg(local_per_usd) r
  from fx_rates group by 1,2;                                                       -- Finance monthly average
create temp view si_usd as select s.*,
  case when s.currency='USD' then s.invoice_amount_local else s.invoice_amount_local/f.r  end usd_inv,
  case when s.currency='USD' then s.invoice_amount_local else s.invoice_amount_local/fo.r end usd_ord
  from si_c s left join fxm f  on f.m =date_trunc('month',s.invoice_date) and f.currency=s.currency
              left join fxm fo on fo.m=date_trunc('month',s.order_date)   and fo.currency=s.currency;
create temp view rt as select distinct * from returns;
create temp view rt_usd as select r.*, dd.region_code region, dd.territory_code home_terr,
  case when r.currency='USD' then r.credit_amount_local else r.credit_amount_local/f.r end usd
  from rt r join distributors dd using(distributor_id)
  left join fxm f on f.m=date_trunc('month',r.return_date) and f.currency=r.currency;
create temp view sc as select s.*, d.region_code region, (issue_date-accrual_date) lag
  from schemes_and_credits s join distributors d using(distributor_id);
create temp view sc_usd as select s.*, case when s.currency='USD' then amount_local else amount_local/f.r end usd
  from sc s left join fxm f on f.m=date_trunc('month',s.accrual_date) and f.currency=s.currency;
create temp view ord as select order_id, any_value(region) region, any_value(home_terr) terr,
  any_value(distributor_id) dist, min(order_date) od, sum(quantity) q, sum(usd_ord) usd
  from si_usd where quantity>0 group by 1;
create temp view retq as select original_order_id oid, sum(quantity) rq, sum(usd) rusd from rt_usd group by 1;
create temp view ordq as select o.*, coalesce(r.rq,0) rq, coalesce(r.rusd,0) rusd,
  date_trunc('quarter',od)::date qstart,
  (date_trunc('quarter',od)::date + interval 3 month - interval 1 day)::date qend
  from ord o left join retq r on r.oid=o.order_id;
```

Fiscal quarters coincide with calendar quarters, so `date_trunc('quarter', ...)` is the fiscal quarter start.

---

## H1: Old bot usage ("hundreds of users a week" vs 80 to 90)

**Verdict: the CDO's "users" claim is refuted. The BI Lead's "eighty or ninety people" is confirmed as the peak. The CDO's "hundreds" is true only for questions.**

Sources: CDO (`01`): "At the peak we had hundreds of people using it every week." BI Lead (`06`): "A few hundred questions a week in the summer of 2025. Maybe eighty or ninety people. We only rolled it out to about a hundred." Doc `05`: "93 users enabled", "Over 400 questions in the week of 23 June".

```sql
select date_trunc('week',asked_at)::date wk, count(*) q, count(distinct user_id) u
from old_bot_usage_log group by 1 order by 2 desc limit 6;
```

| Week starting | Questions | Distinct users |
|---|---|---|
| 30 Jun 2025 | 440 | 81 |
| 23 Jun 2025 | 421 | **89** (peak) |
| 7 Jul 2025 | 415 | 74 |

- Peak weekly distinct users: **89**. Average over all weeks: 29.3. Questions in the week of 23 Jun: 421, so the launch note's "over 400" is correct.
- Users who ever asked: 94, all present in `users_and_roles` (100 users).
- Decay (monthly distinct users): Jun 2025 94, Jul 94, Sep 60, Dec 35, Mar 2026 19, **Jun to Sep 2026: 11 each month**. Questions per month fell from 1,771 (Jul 2025) to 99 (Sep 2026).
- Status (all 9,217 questions): Answered 55.7%, Not understood 22.4%, Error 13.1%, Timeout 8.8%. Average response 26.2 s when answered, 90.0 s on timeouts.
- Feedback was left on 3,144 questions (34%); **77.4% were thumbs-down** (2,432 down, 712 up).
- Language: 28.7% of questions were not in English. Answered rate: English 72.4%, every other language between 6.6% (pa) and 18.6% (mr). Non-English questions make up 55.7% of all unanswered questions.
- Roles using it: Territory Managers 4,847 questions from 34 people; Field Agronomists 1,434 from 29; KAMs 1,427 from 10; Sales Ops Analysts 760 from 6.

```sql
select status, count(*), round(100.0*count(*)/9217,1) from old_bot_usage_log group by 1;
select language_detected, count(*), round(100.0*sum((status='Answered')::int)/count(*),1)
  from old_bot_usage_log group by 1 order by 2 desc;
select round(100.0*sum((feedback='down')::int)/sum((feedback is not null)::int),1) from old_bot_usage_log;
```

Caveat: `user_id` counts users, not unique people outside the roster; all 94 are in the roster.

---

## H2: Pilot +62% vs -45% (India and UK) caused by the bot?

**Verdict: refuted as a causal claim. The pattern is seasonal and repeats a year later.**

Sources: doc `05` table (+62% pilot, -45% other, Jan to Mar vs Apr to Jun 2025). Sales Head (`02`): "the pilot was India, and India always grows in the kharif quarter. You could have piloted a new coffee machine and shown the same chart." CDO (`01`): "The pilot territories were up a lot quarter on quarter and the others were down."

Pilot = region IN plus territory EU-UK1. Sales on order date, USD at the monthly average rate.

```sql
select (case when region='IN' or home_terr='EU-UK1' then 'pilot' else 'other' end) grp,
  case when order_date between date '2025-01-01' and date '2025-03-31' then 'Q1'
       when order_date between date '2025-04-01' and date '2025-06-30' then 'Q2' end q,
  sum(invoice_amount_local) raw_local_mixed, sum(usd_ord) usd_order_date
from si_usd where order_date between date '2025-01-01' and date '2025-06-30' group by all order by 1,2;
-- repeat with the dates shifted to 2026
```

| Group | Basis | Jan to Mar | Apr to Jun | Change |
|---|---|---|---|---|
| Pilot, **2025** (bot launched 17 Mar) | USD | 15.90M | 26.49M | **+66.6%** |
| Other, **2025** | USD | 156.65M | 86.62M | **-44.7%** |
| Pilot, **2026** (bot almost unused) | USD | 18.73M | 30.81M | **+64.5%** |
| Other, **2026** | USD | 155.33M | 82.43M | **-46.9%** |
| Pilot, 2025, *sum of local currencies* | raw | 1,060.1M | 2,124.9M | +100.4% |
| Other, 2025, *sum of local currencies* | raw | 304.1M | 178.4M | -41.3% |

- In 2026 the bot was still asked 128, 116 and 99 questions a month in Jul to Sep by 11 users, so it was not switched off. But nobody was using it as a pilot, and the same +65% / -47% shape appears.
- Doc `05` is closest to the USD figures (-45% reproduces to within 0.3 points; +62% vs my +66.6%). A mixed-currency sum would have shown +100%. I cannot tell from the pack which method the vendor used, so I am not claiming they mixed currencies.
- India alone dominates the pilot group. The "other" group falls because it contains NA and Brazil, whose season peaks in Dec to Apr and Jul to Oct.

Caveat: two-quarter comparisons from a single prior year. The warehouse starts July 2024, so Jan to Jun 2025 is the earliest usable comparison, and no pre-bot baseline of the same quarters exists in the data.

---

## H3: Brazil South returns "weather, nobody saw it coming"

**Verdict: partly. The drought and the returns are real. The claim that nobody could see it coming is not supported: dealer scans fell before the rain failed.**

Sources: Sales Head (`02`): "Brazil South last season was an exception. We shipped heavily before the season, then it didn't rain, and a lot came back in February and March. That was weather." RM Brazil South (`03`): "It was the weather. My distributors sell everything they buy, normally." Distributor (`07`, BR-S01): "Before the rain problem... October, November, my dealers stopped reordering."

BR-S = territories BR-S01 to BR-S04.

**1. The drought is confirmed.**

```sql
select date_trunc('month',week_start)::date m, round(avg(rainfall_pct_of_normal)) pct_normal
from weather_weekly where territory_code like 'BR-S%' group by 1 order by 1;
```

Rain as % of normal in BR-S: Sep 2025 111, Oct 94, **Nov 39, Dec 43, Jan 60**, Feb 2026 107. The first bad week is 3 Nov 2025 (36%).

**2. The returns are confirmed and huge.**

```sql
select date_trunc('month',return_date)::date m, count(*) n, sum(quantity) packs, round(sum(usd)) usd
from rt_usd where home_terr like 'BR-S%' group by 1 order by 1;
```

- BR-S returns run at 2 to 6 per month normally, then **69 in Feb 2026, 92 in Mar, 86 in Apr**: 181,626 packs, about **USD 11.8M** (3.67M + 4.31M + 3.84M). Brazil Central territories in the same window returned under 1,100 packs each; BR-S territories 26,000 to 56,000 each.
- Reasons for these returns: Unsold stock end of season 104,933 packs, Overstock 63,981, Quality 10,685, Near expiry 2,027. So **93.0% of packs are unsold or overstock**.

```sql
select reason, count(*), sum(quantity) from rt_usd
where home_terr like 'BR-S%' and return_date between date '2026-02-01' and date '2026-04-30' group by 1;
```

**3. The orders that came back were loaded before the rain failed, and were a very different size.**

```sql
select date_trunc('month',order_date)::date m, sum(quantity) packs from si_usd
where region='BR' and home_terr like 'BR-S%' and quantity>0 group by 1 order by 1;
```

BR-S packs ordered: Aug 2024 188,209 and Sep 2024 186,469 against **Aug 2025 284,349 (+51%) and Sep 2025 288,970 (+55%)**.

Return rate by month the order was placed (packs returned / packs ordered, via `original_order_id`):

| Order month | Packs ordered | Returned | % |
|---|---|---|---|
| Jul 2025 | 109,377 | 8,469 | 7.7 |
| Aug 2025 | 284,349 | 58,430 | 20.5 |
| Sep 2025 | 288,970 | 59,699 | 20.7 |
| Oct 2025 | 228,412 | 40,392 | 17.7 |
| Nov 2025 | 126,626 | 16,768 | 13.2 |
| Dec 2025 to May 2026 | | | 0 to 3% |

The prior season's Jul to Sep 2024 orders returned at about 0.8% (BR-S, see H4). Rain was 111% of normal in Sep 2025 and 94% in Oct 2025, i.e. normal when most of that stock was shipped.

```sql
select date_trunc('month',od)::date m, sum(q) ordered, sum(rq) returned, round(100.0*sum(rq)/sum(q),1) pct
from ordq where terr like 'BR-S%' and od>=date '2025-06-01' group by 1 order by 1;
```

**4. The sell-out signal was visible before the rain failed.** Weekly packs scanned by enrolled BR-S dealers against the same week a year earlier:

```sql
with w as (select week_start, round(avg(rainfall_pct_of_normal)) pct from weather_weekly
           where territory_code like 'BR-S%' group by 1),
s as (select x.week_start, sum(packs_scanned) sc from dealer_scans x join dealers d using(dealer_id)
      where d.territory_code like 'BR-S%' group by 1)
select w.week_start, w.pct rain_pct, s.sc, p.sc scans_prev_yr, round(100.0*(s.sc-p.sc)/p.sc) yoy_pct
from w join s using(week_start) left join s p on p.week_start=w.week_start-364 order by 1;
```

| Week | Rain % of normal | Scans YoY |
|---|---|---|
| 8 Sep 2025 | 112 | **-60%** |
| 15 Sep | 98 | -50% |
| 22 Sep | 113 | -59% |
| 29 Sep | 123 | -36% |
| 6 Oct | 104 | -17% |
| 13, 20, 27 Oct | 97, 91, 85 | +14%, +29%, -6% |
| 3 Nov | 36 | +28% |
| 10 Nov to 15 Dec (rain 32 to 47%) | | -4%, +21%, -30%, -50%, -30%, -25% |
| 5 Jan 2026 | 25 | -47% |

- The distributor said the slowdown started in October and November. In the scans, October to mid-November is **mixed** (some weeks up). The clear drop is **September 2025**, earlier than he remembers, and then again from late November once the rain failed. So his direction is right and his month is a little off.
- Meanwhile sell-in in Aug to Sep 2025 was up 51% to 55%. Stock went in while scans were weak.

Caveats: only enrolled dealers scan (91 of 143 BR-S dealers), "not every enrolled dealer scans every sale" (data dictionary). Sep 2024 may have been an unusually strong base (113k scans against 62k in Sep 2025). Scan coverage in BR-S for the whole period is the same dealer set, so the year-on-year comparison is like for like, but I have not tested enrolment changes over time (dealer program_joined_date is only in 2022 to May 2024, so enrolment did not change in the window). Whether anyone *could* have acted on the scan signal is a judgement, not tested here.

---

## H4: Quarter-end loading, and returns of loaded stock

**Verdict: partly. There is no general quarter-end spike. The loading is clearly present in one place (Brazil South, FY2025 Q4), but there the returns do not depend on loading in the last two weeks.**

Sources: Finance Controller (`05`): "Quarter-end loading, mostly. Sales pushes stock into distributors to hit a gross target. Some of it sells, some of it doesn't... The incentive plan pays on gross, so nothing changes." Doc `03`: guidance to "close any target gap with confirmed distributor orders before quarter end", and incentive pays 90% to 130% on Sales against target. (Those two are documented policy, not testable in data.)

**1. Share of a quarter's volume ordered in its last 14 days.** A flat month would put 15.4% (14/91 days) there. All orders through 16 Sep 2026 (the last 14 days of the current quarter are excluded).

```sql
select region, count(*) n_orders,
  round(100.0*sum((od>=qend-13)::int)/count(*),1) pct_orders_last14,
  round(100.0*sum(case when od>=qend-13 then q else 0 end)/sum(q),1) pct_packs_last14,
  round(100.0*sum(case when od>=qend-13 then usd else 0 end)/sum(usd),1) pct_usd_last14
from ordq where od<date '2026-09-17' group by 1 order by 1;
```

| Region | Orders | % orders | % packs | % USD |
|---|---|---|---|---|
| BR | 1,445 | 13.5 | 13.5 | 13.6 |
| EU | 1,032 | 15.2 | 17.6 | 16.5 |
| IN | 2,267 | 13.5 | 14.2 | 13.8 |
| NA | 685 | 14.7 | 17.0 | 16.6 |

Region averages sit at or slightly above the 15.4% line. The expected share is not adjusted for the season, so this is a first test, not proof of absence.

Territories with more than 20% of packs in the last 14 days: EU-FR1 35.5, NA-P02 24.6, NA-D01 23.1, EU-IT1 22.6, IN-S02 22.6, EU-PL1 22.1, NA-K01 22.0, EU-ES1 20.9.

**2. Brazil South by fiscal quarter, selected quarters** (packs in last 14 days, and return rate of those packs against the rest of the same quarter):

```sql
select qstart, round(100.0*sum(case when od>=qend-13 then q else 0 end)/sum(q),1) pct_packs_last14,
  round(100.0*sum(case when od>=qend-13 then rq else 0 end)/nullif(sum(case when od>=qend-13 then q else 0 end),0),1) ret_last14,
  round(100.0*sum(case when od<qend-13 then rq else 0 end)/sum(case when od<qend-13 then q else 0 end),1) ret_other
from ordq where terr like 'BR-S%' and od<date '2026-04-01' group by 1 order by 1;
```

| Quarter starting | % packs in last 14 days | Return rate, last 14 days | Return rate, rest of quarter |
|---|---|---|---|
| Jul 2024 (FY24 Q4) | 12.2 | 0.8 | 0.8 |
| Apr 2025 (FY25 Q3) | 32.5 | 0.2 | 0.6 |
| **Jul 2025 (FY25 Q4)** | **28.0** | **19.5** | **18.2** |
| Oct 2025 (FY26 Q1) | 8.7 | 0.0 | 14.6 |

The Jul to Sep 2025 quarter did have 28% of its packs ordered in the last 14 days against 12% the year before. But the stock ordered earlier in the quarter returned at 18.2%, almost the same as the last-14-day stock at 19.5%. So in this case the heavy return rate is a **whole-season** feature, not a last-two-weeks feature.

Outside BR-S, last-14-day return rates are close to the rest of the quarter, with gaps under 1 point in every quarter I checked. By region over all completed quarters (BR included in its own line): EU 1.33 against 1.23, IN 0.97 against 0.99, NA 1.12 against 0.74, BR 5.58 against 4.08.

Largest example: D1027 ordered 27,015 packs in the last 14 days of Jul to Sep 2025 and returned 29.9%; D1020 ordered 39,408 and returned 15.0%.

**Not tested:** whether the loading is *caused* by the gross-based incentive; the data has no incentive payout table.

---

## H5: Credit notes: 30-day policy vs "within a month" vs 4 months vs 6 months

**Verdict: partly.** Finance's "most within a month or so" fails on the numbers overall and badly in India, where Finance itself says "India is slower". The distributor's four months is not visible in his own territory, but is visible in two others. The TM's six months is supported by credits still pending.

Sources: policy, doc `04`: "The credit note must be issued within 30 days of accrual." Finance Controller (`05`): "India is slower. There's a manual validation step... I'd say most credits are out within a month or so." Distributor Owner (`07`, BR-S01): "Approved in October. Credit note received... end of February. Four months." TM Vidarbha (`04`, IN-W01): "Some are from April, May. Six months."

```sql
select region, count(*) n, round(median(lag)) med, round(avg(lag),1) av,
  round(quantile_cont(lag,0.9)) p90,
  round(100.0*sum((lag<=30)::int)/count(*),1) pct_le30,
  round(100.0*sum((lag>120)::int)/count(*),1) pct_gt120, max(lag)
from sc where status='Issued' group by 1 order by 1;
```

| Region | Issued credits | Median days | P90 | % within 30 days | % over 120 days | Max |
|---|---|---|---|---|---|---|
| NA | 340 | 33 | 43 | 40.6 | 0.0 | 45 |
| EU | 516 | 33 | 43 | 43.4 | 0.0 | 45 |
| BR | 700 | 34 | 45 | 37.0 | 6.3 | 238 |
| **IN** | 1,083 | **77** | 142 | **0.0** | 12.4 | 238 |
| All | 2,639 | 41 | | **23.5** | 6.7 | 238 |

- The pattern is steady over time: median 39 to 45 days in every accrual quarter from Jul 2024 to Jul 2026.
- Scheme type matters little within a region (India: Early order 77, Loyalty 78, Seasonal push 61, Volume rebate 78 days).
- **Distributor's four months:** his territory BR-S01 shows median 28 to 34 days and a **maximum of 45 days** across 84 credits (volume rebate: median 31, max 44). His example is not in the table. But Brazil has 44 credits over 120 days, all in **BR-S02 (29 credits, median 168 days) and BR-C04 (15, median 166)**. So four months is real in Brazil, in other territories.
- Note the distributor measured from "approved in October" and the table measures from `accrual_date`. I cannot tell whether they differ for his case.

**Credits still pending at the extract (status Accrued):**

```sql
select region, count(*) n_accrued, round(sum(amount_local)) amt_local,
  round(avg(date '2026-09-30'-accrual_date)) avg_age, max(date '2026-09-30'-accrual_date) max_age,
  sum(((date '2026-09-30'-accrual_date)>30)::int) older30, sum(((date '2026-09-30'-accrual_date)>90)::int) older90
from sc where status='Accrued' group by 1;
```

| Region | Pending | Value | Value in USD | Older than 30 days | Older than 90 days | Oldest |
|---|---|---|---|---|---|---|
| IN | 97 | INR 134.1M | about 1.53M | **97 (all)** | 10 | 180 days |
| BR | 14 | BRL 2.26M | about 0.39M | **14 (all)** | 8 | 179 days |

All 111 pending credits are past the 30-day policy. Oldest accrual is 3 Apr 2026, so the TM's "six months" matches. NA and EU have none pending.

**Disputes (receivables snapshot 31 Aug 2026):** 12 distributors withhold payment (3 BR, 9 IN), disputed total USD 0.86M (BR 0.39M, IN 0.48M), against total outstanding of about USD 152.7M. **All 12 have a pending credit older than 30 days.** For 7 of the 12 the disputed amount equals their pending credits exactly; BR disputed total (BRL 2,255,914) equals the BR pending credit total to the unit.

```sql
with a as (select distributor_id, disputed_local from receivables_aging
           where snapshot_date=date '2026-08-31' and disputed_local>0),
p as (select distributor_id, sum(amount_local) pend from sc where status='Accrued' group by 1)
select count(*), sum((abs(a.disputed_local-p.pend)<1)::int), sum((p.pend is null)::int) from a left join p using(distributor_id);
```

Caveat: the snapshot is 31 Aug, the pending list is at 30 Sep. Pending credits that accrued after 31 Aug would not be in the snapshot. Latest accrual date is 15 Aug 2026, so none are.

---

## H6: Brazil "basically caught up" vs rows stopping at the last good load

**Verdict: refuted.** The BI Lead says (`06`): "Brazil had a problem in August. They moved to a new ERP instance on the tenth and the extract views changed. We patched it. It's basically caught up now, maybe a day or two behind on some days." Also: "After that I stopped getting emails, so I assume it's stable."

```sql
select table_name, region, status, count(*), min(max_business_date), max(max_business_date)
from table_load_log where region in ('BR','EU') group by all order by 1,2,3;
select load_started_at::date d, status, max_business_date from table_load_log
where region='BR' and table_name='sell_in_orders' order by 1 desc limit 14;
```

- Brazil: **149 non-success loads, 82 failed ("schema mismatch on source view") and 67 skipped ("upstream extract not ready")**. Other regions and the global feeds: 0 across all of 92 daily loads per table.
- First Brazil failure **11 Aug 2026**, which matches the ERP move on the tenth. Last on **30 Sep 2026**, the extract date. 37 distinct days with a failure or skip, so the problem did not end after "a few days".
- Brazil sell-in loads in the last two weeks of September: 18 Sep failed, 19 failed, 20 failed, **21 success**, 22 failed, 23 failed, **24 success**, 25 to 27 skipped, **28 success**, 29 failed, 30 skipped.
- A "success" still lags: the load of 28 Sep reached data of 21 Sep, 24 Sep reached 15 Sep, 21 Sep reached 13 Sep, 17 Sep reached 8 Sep.
- In the tables: Brazil sell-in `max(order_date)` is **20 Sep 2026** (invoices to 21 Sep). NA, EU and IN reach 28 or 29 Sep. Brazil dealer scans stop at the week of 21 Sep. This matches the data dictionary: "Brazil rows run to the last successful Brazil load."
- The BI Lead's "a day or two behind" is wrong by 9 to 10 days for Brazil at the extract date (30 Sep minus 20 or 21 Sep). The last Brazil receivables load that succeeded reached 31 Jul.
- Impact: Brazil FY2026 Q4 (Jul to Sep) is incomplete. Any "Brazil this quarter" figure silently omits the last 9 to 10 days. This is the exact thing the pack says users complained about ("Data is old, missing last week": 119 thumbs-down comments).

Caveat: the log starts 1 Jul 2026, so I cannot say whether Brazil failed in earlier periods.

---

## H7: Sales (gross, order date, local currency) vs Net sales (invoice date, USD, minus returns and credits)

**Verdict: confirmed. The gap is material overall, large in Brazil, and moves a lot between quarters.**

Sources: Sales, doc `03` (gross, order date, local, "Returns and credit notes do not reduce Sales"). Net sales, doc `04` (invoice date; returns by return date; scheme credits by accrual date excluding cancelled; negative invoice lines treated as returns; USD at the monthly average rate of the transaction month). Sales Head (`02`): "India was on track. The controller said India was short."

Method: Sales in USD converted for comparison (the real Sales metric stays in local currency, which cannot be summed across a region with two currencies). Net sales = gross invoiced (positive lines, invoice date) minus the absolute value of negative lines minus returns (return date) minus non-cancelled scheme credits (accrual date). Dedup applied to both sides.

```sql
-- per region and period; lo defines the date windows
select region,
 (select sum(usd_ord) from si_usd x where x.region=g.region and x.order_date between lo.a and lo.b and quantity>0) sales,
 (select sum(usd_inv) from si_usd x where x.region=g.region and x.invoice_date between lo.a and lo.b and quantity>0) gross_inv,
 (select coalesce(-sum(usd_inv),0) from si_usd x where x.region=g.region and x.invoice_date between lo.a and lo.b and quantity<0) neg_lines,
 (select coalesce(sum(usd),0) from rt_usd x where x.region=g.region and x.return_date between lo.a and lo.b) returns,
 (select coalesce(sum(usd),0) from sc_usd x where x.region=g.region and x.accrual_date between lo.a and lo.b and status<>'Cancelled') credits
from lo cross join (select distinct region_code region from distributors) g;
```

**FY2026 (1 Oct 2025 to 30 Sep 2026), USD millions:**

| Region | Sales | Gross invoiced | Neg. lines | Returns | Scheme credits | Net sales | Gap vs Sales |
|---|---|---|---|---|---|---|---|
| BR | 170.14 | 173.60 | 0.10 | 12.92 | 14.09 | 146.48 | **13.9%** |
| EU | 124.07 | 124.27 | 0.11 | 1.36 | 7.47 | 115.33 | 7.0% |
| IN | 88.11 | 88.22 | 0.09 | 0.68 | 5.76 | 81.69 | 7.3% |
| NA | 177.94 | 178.16 | 0.09 | 1.75 | 11.43 | 164.89 | 7.3% |
| **Total** | **560.3** | | | | | **508.4** | **9.3%** |

Brazil is truncated at 20 to 21 Sep (see H6).

**Single quarters, same method:**

| Period | Region | Sales | Net sales | Gap |
|---|---|---|---|---|
| FY26 Q2 (Jan to Mar 2026) | BR | 35.28 | 24.99 | **29.2%** |
| FY26 Q2 | NA | 80.89 | 82.23 | **-1.7%** (Net above Sales) |
| FY26 Q3 (Apr to Jun 2026) | BR | 20.97 | 13.74 | **34.5%** |
| FY26 Q3 | NA | 37.04 | 29.75 | **19.7%** (credits 6.79M) |
| FY26 Q3 | all | 113.4 | 95.3 | 16.0% |
| FY25 Q4 (Jul to Sep 2025) | all | 148.5 | 141.3 | 4.9% |

- The gap ranges from -1.7% to 34.5% by region and quarter. In Brazil's returns quarters it is a third of Sales. Net sales are larger than Sales in one cell (NA Q2); gross invoiced there (83.92) is above Sales (80.89), which is likely order-date versus invoice-date timing at the quarter edge, but I did not test that.
- Region *ranking* does not change: FY2026 is NA, BR, EU, IN on both Sales and Net sales, and FY26 Q3 is NA, IN, EU, BR on both. What changes is the size: NA drops from 37.04 to 29.75 in Q3 and BR from 20.97 to 13.74.
- This matches the Sales Head's story of a number argued for twenty minutes: the gap is not noise and is concentrated in specific regions and quarters.
- Return rate also has two definitions (doc `03` packs by season, doc `04` USD by period); I did not compute both here.

Caveats: the Sales definition has no conversion, so a USD "Sales" is my construct for comparison; the monthly average rate uses only published days; invoice-date and order-date windows are not the same population at period edges.

---

## H8: The old bot failed on data traps, not model quality

**Verdict: partly.** Every named trap exists in the data and each one produces a large wrong number. But the old bot's logs show that a bigger share of failures were understanding, language, speed and errors, which are not data traps.

Sources: Finance Controller (`05`): "Duplicates from ERP re-extracts. Returns sometimes booked as negative invoice lines... Old territory codes. Treasury misses a day of rates." BI Lead (`06`): "Duplicates in sell-in and returns when the ERP re-sends a batch... old codes still show up... lower case and missing dashes. FX has gaps on some business days, and Brazil has no rates on its market holidays." CDO (`01`): "Honestly the models weren't good enough."

**Part A: how big each trap is (FY2026, order date 1 Oct 2025 to 30 Sep 2026, unless stated).**

| Trap | Evidence | Wrong number it produces |
|---|---|---|
| Duplicate sell-in rows | 252 exact copies (1.5%); returns 19 | FY2026 sales **USD 568.3M with duplicates vs 559.9M without**: +USD 8.4M here, USD 20.2M across all history |
| Mixed currencies | 6 currencies in one column | FY2026 `SUM(invoice_amount_local)` = **9,110.5M** vs USD 559.9M: **16x too high**. Region sums: IN 7,684M, BR 988M, NA 180M, EU 109M |
| Legacy or malformed territory codes | **1,298 lines (7.6%)**: 641 legacy, 657 lower case, spaces or missing dash | A `GROUP BY territory_code` splits each territory into variants. Top territories' totals: NA-P02 correct 44.38M vs 42.27M by exact code; NA-C02 35.93M vs 32.16M; BR-S01 27.06M vs 24.42M |
| Negative invoice lines | 60 lines, USD -0.79M | Counted in gross Sales, counted as returns in Net sales |
| FX gaps | 6 weekdays with no rate (BRL alone 5) | A join on invoice date has no rate for **4,603 non-USD lines** because 5,103 invoice dates fall on weekends. Monthly average avoids it |
| Gross vs net | see H7 | 9.3% overall, up to 34.5% for a region and quarter |
| Stale Brazil | see H6 | Brazil quarter missing 9 to 10 days |

```sql
select count(*) lines_no_daily_rate from si s where currency<>'USD'
  and not exists(select 1 from fx_rates f where f.rate_date=s.invoice_date and f.currency=s.currency);   -- 4603
select t.territory_code,
  (select round(sum(usd_ord)/1e6,2) from si_usd x where x.home_terr=t.territory_code and order_date between date '2025-10-01' and date '2026-09-30') correct,
  (select round(sum(usd_ord)/1e6,2) from si_usd x where x.territory_code=t.territory_code and order_date between date '2025-10-01' and date '2026-09-30') exact_code
from territories t order by 2 desc limit 6;
```

The "exact_code" figures above also have duplicates removed, so the gap shown is purely the code issue.

**Part B: what the old bot's users actually reported.**

```sql
select feedback_comment, status, count(*) from old_bot_usage_log where feedback='down' group by all order by 3 desc;
```

Thumbs-down comments (2,432 in total):

| Group | Comments | Count | Share |
|---|---|---|---|
| **Understanding and language** | Did not understand my question | 732 | 30.1% |
| **Speed** | Too slow, gave up | 543 | 22.3% |
| **Data traps and definitions** | Number does not match the BI dashboard 366; Gross, Finance number is different 200; Mixed up currencies 164; Data is old 119; Wrong territory 91 | 940 | 38.7% |
| Forecast not explainable | | 92 | 3.8% |
| No comment | | 125 | 5.1% |

- Data traps and definitions are the single largest *category* of thumbs-down (38.7%), but understanding plus speed together are **52.4%**.
- Looking at all 9,217 questions, not only rated ones: **44.3% got no answer at all** (Not understood 22.4%, Error 13.1%, Timeout 8.8%). None of those can be explained by a data trap, because no number was returned.
- Of the 1,598 questions that were Answered and rated down, 1,032 (65%) are data or definition complaints (Number does not match 366, Gross 200, Currencies 164, Data old 119, Forecast 92, Territory 91). The remainder are "Too slow" 292, "Did not understand" 149 and no comment 125.
- Language is a separate failure: non-English questions are 28.7% of volume and 55.7% of unanswered ones.
- "Wrong territory" (91 comments) and the RM's report in doc `06` that "a territory manager could see other territories' numbers" point at access control. The log cannot confirm either, since it holds the question but not the answer or the rows returned.

**Reading:** the traps exist and are large. They explain most of what went wrong *when the bot answered*. They do not explain the 44% of questions that never got an answer. "Not model quality" is not supported by the log; "traps as the only cause" is not either.

---

## Open items and cross-checks I could not close

- H2: I cannot see how the vendor computed +62%, only that USD at monthly rates gets within 5 points of it.
- H3: whether the September scan drop was visible in any report the field or Brazil management had is not in the pack.
- H4: no incentive payout table, so the link from the gross-based incentive to the loading is untested.
- H5: the distributor's measurement start ("approved") may differ from `accrual_date`.
- H6: no log history before 1 Jul 2026.
- H8: the usage log holds questions and feedback only, not the answers, so I cannot test the "wrong territory" access claim.
- Brazil FY2026 Q4 and the September receivables snapshot are missing from the warehouse, so any figure that spans them is incomplete.

## Evidence by theme (no ranking, for your call on the core problem)

| Theme | What the data shows |
|---|---|
| Trust and definitions | Sales vs Net gap of 9.3% overall, 29% to 35% for Brazil in the returns quarters. Six data traps all exist. 38.7% of thumbs-down about numbers or definitions. |
| Not answering at all | 44.3% of old bot questions unanswered. Non-English questions are 28.7% of volume and answered 6.6% to 18.6% of the time outside English. |
| Early warning / prioritisation | Brazil South: scans fell 36% to 60% year on year in Sep 2025 while sell-in rose 51% to 55%; the stock returned at about 20% (against about 1% a year earlier). |
| Credits and receivables | 23.5% of credits within 30 days; India median 77 days; 111 credits still pending past 30 days (oldest 180); all 12 distributors with disputes have such a credit. |
| Data freshness | Brazil stale by 9 to 10 days at extract, 149 bad loads since 11 Aug. |
| Adoption | Old bot peaked at 89 users a week; 11 users a month now. |

---

# Follow-up checks

Same method and views as above (dedup, home territory, monthly-average FX). Extra helper views are defined inline. Brazil is truncated at 20 to 21 Sep 2026. These checks do not choose the core problem.

## F1. Non-exact duplicates in sell_in_orders and returns

**Verdict: refuted as a material problem. 5 candidate pairs in sell-in, worth about USD 100K in all history; none in returns.**

Definition used: after exact dedup, rows with the same distributor, product, order date and quantity but different `line_id`.

```sql
create temp view g as select distributor_id, product_id, order_date, quantity, count(*) n, count(distinct order_id) n_orders
  from si where quantity>0 group by all having count(*)>1;
select count(*) grps, sum(n-1) extra_rows, sum((n_orders>1)::int) diff_order_ids from g;     -- 5, 5, 0
select s.order_id, s.line_id, s.distributor_id, s.product_id, s.order_date, s.quantity,
       s.unit_price_local, s.discount_pct, s.invoice_amount_local, s.currency, round(s.usd_ord) usd
from si_usd s join g using(distributor_id,product_id,order_date,quantity) order by s.order_id, s.line_id;
-- value if the smaller (or larger) line of each pair is the spurious one
with x as (select distributor_id,product_id,order_date,quantity, min(usd_ord) lo, max(usd_ord) hi
           from si_usd where quantity>0 group by all having count(*)>1) select round(sum(lo)), round(sum(hi)) from x;
-- returns: same distributor, product, return date and quantity
select count(*) from (select distributor_id, product_id, return_date, quantity from rt group by all having count(*)>1);   -- 0
```

| Order | Distributor | Product | Date | Qty | Line A (price, disc, amount) | Line B | USD of smaller line |
|---|---|---|---|---|---|---|---|
| SO601938 | D1043 | SD-CRN-01 | 5 Oct 2024 | 90 | 1507.50, 0%, 135,675 BRL | 1526.58, 0%, 137,392 BRL | 25,221 |
| SO602941 | D1021 | SD-COT-02 | 16 Mar 2025 | 26 | 799.14, 0%, 20,778 BRL | 788.00, 5%, 19,464 BRL | 3,510 |
| SO604329 | D1112 | CP-HRB-01 | 27 Sep 2025 | 24 | 8708.78, 0%, 209,011 INR | 8699.40, 2%, 204,610 INR | 2,316 |
| SO604989 | D1008 | SD-CRN-01 | 29 Jan 2026 | 198 | 277.81, 5%, 52,256 USD | 283.11, 3%, 54,374 USD | 52,256 |
| SO605631 | D1029 | SD-CRN-01 | 20 Apr 2026 | 68 | 1560.44, 8%, 97,621 BRL | 1625.67, 0%, 110,546 BRL | 16,649 |

- **5 groups, 5 possible extra rows, 0 with a different order id.** All five sit inside one order, on adjacent line ids, with the same product and quantity but a price and discount that differ slightly (price spread about 1.8% on average, discount differs in 4 of 5). That looks like a re-priced line, not an ERP re-send, but the data cannot tell a genuine second line from a spurious one.
- **Value: USD 99,951 if the smaller line of each pair is spurious, USD 104,879 if the larger.** In FY2026 only 2 pairs (about USD 68.9K) against USD 560.3M of sales, i.e. 0.012%. For comparison, the 252 exact duplicates are worth about USD 20.2M.
- **Returns: 0 groups** with the same distributor, product, return date and quantity. No two returns for the same distributor and product have a credit amount within 1 local unit of each other. 15 distributor-product-original-order combinations have two returns, but they differ in date and quantity (for example RT70355 and RT70356 on SO602964: 3 packs on 15 Jun 2025 and 28 packs on 17 Sep 2025), so they read as partial returns.
- The earlier note that the exact-duplicate rule is sufficient stands.

## F2. Brazil control: BR-S against BR-C, Jul 2024 to Mar 2026

**Verdict: partly. Sep 2024 was a high month for both groups, not a BR-S quirk, so the base is not unusual. BR-C also dipped in Sep 2025, but by about 6% against 45% for BR-S.**

```sql
create temp view wk as
  select x.week_start, case when d.territory_code like 'BR-S%' then 'S' when d.territory_code like 'BR-C%' then 'C' end grp,
         sum(packs_scanned) sc, count(distinct x.dealer_id) dealers
  from dealer_scans x join dealers d using(dealer_id) where d.territory_code like 'BR-%' group by 1,2;
create temp view w2 as select week_start, sum(case when grp='S' then sc end) s, sum(case when grp='C' then sc end) c
  from wk where week_start<=date '2026-03-31' group by 1;
select week_start, s, c, round(s*1.0/c,2) ratio_s_over_c from w2 where week_start between date '2024-08-26' and date '2024-10-14'
   or week_start between date '2025-08-25' and date '2025-10-13' order by 1;
select count(*), round(avg(s*1.0/c),2), round(stddev(s*1.0/c),2), round(median(s*1.0/c),2) from w2;
select week_start, round(s*1.0/c,2) r from w2 where s*1.0/c<=0.67 order by 1;
```

Setup: 143 BR-S dealers (91 enrolled) and 139 BR-C dealers (90 enrolled). Packs scanned per month:

| Month | BR-S scans | BR-C scans | BR-S sell-in packs | BR-C sell-in packs |
|---|---|---|---|---|
| Aug 2024 | 44,975 | 51,504 | 188,209 | 192,692 |
| **Sep 2024** | **113,175** | **102,106** | 186,469 | 181,224 |
| Oct 2024 | 70,249 | 74,763 | 159,632 | 164,198 |
| Aug 2025 | 44,362 | 61,188 | 284,349 | 216,775 |
| **Sep 2025** | **62,402** | **96,230** | **288,970** | **177,266** |
| Oct 2025 | 72,356 | 89,215 | 228,412 | 168,574 |
| Nov 2025 | 57,649 | 66,474 | 126,626 | 115,858 |
| Dec 2025 | 45,217 | 59,456 | 74,598 | 83,547 |

- **Was Sep 2024 unusually high?** Yes in absolute terms (it is the highest month in the window for BR-S, 113,175), but BR-C shows the same spike (102,106, its highest month too). The BR-S to BR-C ratio in Sep 2024 was 1.11, against a window mean of 1.02 (weekly sd 0.34, median 0.99). So it is a regional seasonal peak (Jul to Oct is Brazil's main sell-in window), not a BR-S anomaly. It makes year-on-year comparisons for Sep harsh for both groups, which is why the control matters.
- **Did BR-C also drop in Sep 2025?** Yes, but much less. BR-C Sep scans 96,230 against 102,106 (**-5.8%**), weekly -24%, -9%, -11%, -6% (8 Sep to 29 Sep). BR-S: 62,402 against 113,175 (**-44.9%**), weekly -60%, -50%, -59%, -36%.
- **Sell-in side of the same month:** BR-S +55% (288,970 against 186,469); BR-C -2% (177,266 against 181,224). Scans per pack sold in Sep: BR-S 0.61 in 2024 to 0.22 in 2025; BR-C 0.56 to 0.54. The BR-S fall in the ratio is the part BR-C does not share.
- **BR-S to BR-C weekly ratio:** 12 of 92 weeks sit at or below 0.67 (two of the four Sep 2025 weeks, 8 Sep at 0.51 and 22 Sep at 0.66; the other two are 0.67). **10 of the 12 are on or after 11 Aug 2025**; the two earlier ones are 14 Oct 2024 and 14 Apr 2025. Five of the ten fall before the rain failure on 3 Nov (11 Aug, 18 Aug, 8 Sep, 22 Sep, 27 Oct); the other five (24 Nov to 5 Jan) are inside the drought. Weekly noise is large (sd 0.34), so I would not lean on a single week, but the cluster starting in August is not noise by this count.
- **Rain control:** BR-C stayed normal. Weekly BR-C rainfall as % of normal ranged 89 to 142 across Nov 2025 to Jan 2026, where BR-S ranged 25 to 57 (one wet week at 124). So BR-C is a good no-drought control for the rain, and it did not show the returns (Brazil Central territories each returned under 1,100 packs in Feb to Apr 2026, H3).
- Active scanning dealers per month are similar in both groups (BR-S 39 to 53, BR-C 37 to 60), so the comparison is not distorted by who scans.

Caveats: only enrolled dealers scan. BR-C sell-in also followed a calendar pattern (it shipped less in Sep than in Aug 2025), so a part of the BR-C dip in scans is plausible. One prior year is a thin base.

## F3. Brazil rows in the 31 Aug 2026 receivables snapshot

**Verdict: the rows are not carried forward from the stale load (refuted), but the load log gives no successful load that could have produced them, so their provenance is unexplained.**

```sql
create temp view r as select d.region_code reg, a.distributor_id, a.snapshot_date sd,
  a.total_outstanding_local t, a.not_due_local nd, a.overdue_1_30_local o1, a.overdue_31_60_local o2,
  a.overdue_61_90_local o3, a.overdue_90_plus_local o4, a.disputed_local ds,
  lag(a.total_outstanding_local) over w pt, lag(a.not_due_local) over w pnd, lag(a.overdue_1_30_local) over w po1,
  lag(a.overdue_31_60_local) over w po2, lag(a.overdue_61_90_local) over w po3, lag(a.overdue_90_plus_local) over w po4,
  lag(a.disputed_local) over w pds
  from receivables_aging a join distributors d using(distributor_id)
  window w as (partition by a.distributor_id order by a.snapshot_date);
select reg, sd, count(*) n, sum((t=pt and nd=pnd and o1=po1 and o2=po2 and o3=po3 and o4=po4 and ds=pds)::int) identical_all,
  round(median(abs(t-pt)/nullif(pt,0)),3) med_abs_pct_change from r where sd>=date '2026-05-31' group by all order by 1,2;
select load_started_at, status, max_business_date, rows_loaded, region from table_load_log
  where table_name='receivables_aging' order by region, load_started_at;
```

| Region | Rows at 31 Aug 2026 | Identical to 31 Jul | Of which non-zero balance | Median absolute change in outstanding vs July |
|---|---|---|---|---|
| BR | 34 | 4 | **0** (all four are zero-balance distributors D1032, D1047, D1040, D1046) | 26.4% |
| EU | 24 | 1 | 0 | 12.4% |
| IN | 53 | 3 | 0 | 13.9% |
| NA | 16 | 2 | 0 | 29.7% |

- A carried-forward snapshot would copy July. **No Brazil distributor with a balance has an identical row** (0 of 30), and the median change (26.4%) is in the normal range of the other regions month to month (12% to 30%). Buckets add up to the total on every row, as profiled earlier.
- The load log disagrees with the table. Brazil receivables loads: 9 Jul success (reached 30 Jun), 9 Aug success (reached **31 Jul**), 9 Sep **failed** (schema mismatch). EU, IN and NA all have a success on 9 Sep reaching 31 Aug. So the log says Brazil's latest successful snapshot is 31 Jul, yet the table holds 34 distinct Brazil rows dated 31 Aug.
- So: the 31 Aug Brazil rows look like fresh numbers, but nothing in the log shows how they got there (a manual load, a later re-run or a log gap are all possible; I cannot tell which). I would treat them as unverified until the BI team confirms the source. Their total is BRL 401.2M, about USD 68.7M at the August rate.

## F4. H9: targets against sell-in for BR-S, FY2025 and FY2026

**Verdict: partly confirmed. The FY2026 targets were not raised in step with the FY2025 surge: three of four BR-S territories got about +14% over last year's *target*, which is roughly last year's *actual*, with Q4 set 9% below the surge level. The exception is BR-S03.**

Sales on the Sales Ops definition (gross, order date, local currency, dedup, all lines); targets are gross in BRL.

```sql
create temp view sales_q as select home_terr terr, date_trunc('quarter',order_date)::date qs, p.category cat,
  sum(invoice_amount_local) sales from si_usd s join products p using(product_id) group by all;
create temp view tq as select territory_code terr, quarter_start qs, fiscal_year fy, fiscal_quarter fq,
  product_category cat, target_gross_local tgt from targets;
select fy, fq, qs, round(sum(tgt)/1e6,1) target_m, round(sum(sales)/1e6,1) sales_m, round(100*sum(sales)/sum(tgt)) ach_pct
from tq left join sales_q using(terr,qs,cat) where terr like 'BR-S%' group by all order by qs;
select territory_code, round(sum(case when fiscal_year='FY2026' then target_gross_local end)
  /sum(case when fiscal_year='FY2025' then target_gross_local end)*100-100,1) from targets where territory_code like 'BR-%' group by 1;
```

BR-S, BRL millions:

| Quarter | Target | Sales (gross) | Achievement |
|---|---|---|---|
| FY25 Q1 (Oct to Dec 2024) | 127.0 | 116.6 | 92% |
| FY25 Q2 | 87.0 | 92.5 | 106% |
| FY25 Q3 | 55.3 | 56.0 | 101% |
| **FY25 Q4 (Jul to Sep 2025)** | 199.3 | **267.9** | **134%** |
| FY26 Q1 | 154.6 | 162.1 | 105% |
| FY26 Q2 | 110.6 | 113.9 | 103% |
| FY26 Q3 | 67.7 | 63.5 | 94% |
| FY26 Q4 (to 20 Sep only) | 243.1 | 194.3 | 80% (incomplete) |

- FY2025 full-year BR-S: target 468.5, sales 532.9, **114%** (the RM says 111%, `03`; the 3-point gap is the date basis: the same BR-S sales against the same target are 113.7% by order date, the Sales Ops basis I used, and 111.0% by invoice date, so his figure is consistent with invoice dates, though I cannot confirm that is what he used). Q4 alone is 134%.
- **Target growth FY26 over FY25 by territory:** BR-S01 +13.8%, BR-S02 +16.2%, **BR-S03 +75.4%**, BR-S04 +13.5%; BR-C 13.8% to 15.6%. So BR-S got the same uplift as BR-C (about +14%) except S03.
- **Set against actuals:** FY26 target against FY25 *sales*: S01 163.8 against 160.4 (+2%), S02 148.9 against 153.4 (-3%), S04 149.0 against 145.1 (+3%), S03 114.3 against 74.0 (+54%). For three territories the new target equals last year's actual almost exactly. This is the RM's "This season's target cannot be set only by comparing with last season" in numbers: it was set almost exactly from last season.
- **Not in step with the surge by quarter.** Q4 FY25 BR-S sales were 267.9; the FY26 Q4 target is 243.1, **9% below that** but +22% on the Q4 FY25 target (199.3). The surge was a year-on-year rise of 61% to 106% by territory in Jul to Sep (Q4 FY25 against Q4 FY24: S01 82.9 against 51.3, S02 78.9 against 49.0, S03 37.2 against 18.1, S04 68.8 against 41.6) while targets rose about 14%.
- FY26 achievement was met on gross in Q1 to Q3 (105%, 103%, 94%) in the very year of the drought, because the Oct to Nov 2025 orders count in full (see F6). BR-C missed throughout (FY25 89%, FY26 Q1 to Q3 82%), so BR-S is the only Brazil group above target.
- Q4 FY26 cannot be judged: Brazil data stops on 20 Sep. Through 20 Sep, BR-S sales are 194.3 against 212.5 for the same dates a year earlier (-9%).

Caveat: no target-setting documentation is in the pack, so I can show the arithmetic, not the method used.

## F5. H10: sell-in to scans ratio for BR-S distributors, Aug to Sep 2025

**Verdict: refuted. The ratio does not rank the distributors by later returns (rank correlation +0.36, and in the wrong direction), and every distributor returned heavily.**

Scans are attributed to a distributor through `dealers.distributor_id` (the main supplying distributor). Return rate = packs returned against the original orders placed 1 Aug to 30 Sep 2025, joined on `original_order_id`.

```sql
create temp view sin as select dist distributor_id, sum(q) sellin, sum(rq) returned from ordq
  where terr like 'BR-S%' and od between date '2025-08-01' and date '2025-09-30' group by 1;
create temp view scn as select dl.distributor_id,
  sum(case when x.week_start between date '2025-08-01' and date '2025-09-30' then packs_scanned end) scans
  from dealer_scans x join dealers dl using(dealer_id) group by 1;
create temp view h as select sin.distributor_id, sin.sellin, coalesce(scn.scans,0) scans,
  round(coalesce(scn.scans,0)*1.0/sin.sellin,3) scan_per_sellin, round(100.0*sin.returned/sin.sellin,1) ret_pct
  from sin left join scn using(distributor_id);
select round(corr(r1,r2),3) from (select rank() over (order by scan_per_sellin) r1, rank() over (order by ret_pct) r2 from h);
```

| Distributor | Territory | Sell-in packs | Scans | Scans per pack | Packs returned (%) |
|---|---|---|---|---|---|
| D1025 | BR-S02 | 26,653 | 1,332 | 0.050 | 14.7 |
| D1018 | BR-S01 | 57,856 | 7,305 | 0.126 | 18.1 |
| D1031 | BR-S04 | 25,251 | 3,261 | 0.129 | 24.0 |
| D1021 | BR-S02 | 12,012 | 1,590 | 0.132 | 9.3 |
| D1017 | BR-S01 | 47,122 | 6,265 | 0.133 | 16.7 |
| D1032 | BR-S04 | 9,110 | 1,224 | 0.134 | 25.1 |
| D1024 | BR-S02 | 23,446 | 3,927 | 0.167 | 22.0 |
| D1019 | BR-S01 | 24,696 | 4,178 | 0.169 | 18.1 |
| D1030 | BR-S04 | 52,596 | 9,194 | 0.175 | 23.1 |
| D1023 | BR-S02 | 64,253 | 11,723 | 0.182 | 25.1 |
| D1020 | BR-S01 | 60,089 | 12,636 | 0.210 | 15.5 |
| D1028 | BR-S03 | 15,815 | 3,793 | 0.240 | 21.4 |
| D1033 | BR-S04 | 58,171 | 14,134 | 0.243 | 25.8 |
| D1022 | BR-S02 | 43,263 | 10,694 | 0.247 | 21.8 |
| D1027 | BR-S03 | 52,986 | 15,508 | 0.293 | 21.3 |

- **Rank correlation (Spearman) between scans per pack and return rate: +0.36 on 15 distributors.** If a low ratio flagged the distributors that would return most, this would be strongly negative. It is weakly positive and not distinguishable from zero at this sample size (approximate p about 0.19 by my calculation).
- Other rank correlations against return rate: sell-in growth over the prior year +0.20; size of Aug to Sep sell-in +0.12; change in the ratio against the prior year +0.14; enrolled-dealer share +0.01. None ranks them.
- **The return rate hardly varies in a way the ratio could explain:** all 15 distributors returned between 9.3% and 25.8% (a year earlier the whole group returned about 1%). The shock hit every distributor in the sub-region. The scan ratio is also low for all (0.05 to 0.29).
- The bottom distributor on the ratio (D1025, 0.050) has only 1 of 4 dealers enrolled, so its ratio mostly reflects coverage, not demand. Scans cover enrolled dealers only, which limits any per-distributor use of them.
- H10 as written ("only per distributor against itself over time") is not tested by this, which compares distributors with each other. A within-distributor series would be a different test.

## F6. My own question: if later returns are attributed back to the quarter the stock was ordered in, would BR-S have hit target?

Why this one: doc `03` pays the territory manager incentive on gross Sales against target from 90% achievement, capped at 130%, and doc `04` says Finance counts returns when they happen. Returns land in a later quarter than the order, so a gross achievement can look fine while the stock later comes back. Nobody asked what the achievement would have been had the returns stayed with their order.

**Answer: in Q4 FY25, 134% gross becomes 111% once the later returns are attributed back to it; in Q1 FY26, 105% becomes 90%. One territory falls from the payout threshold to below it.**

```sql
create temp view rloc as select original_order_id oid, sum(credit_amount_local) rc from rt group by 1;
create temp view ol as select order_id, any_value(home_terr) terr, min(order_date) od, sum(invoice_amount_local) amt from si_usd group by 1;
create temp view t as select territory_code terr, quarter_start qs, sum(target_gross_local) tgt from targets group by 1,2;
select t.terr, t.qs, round(t.tgt/1e6,1) target_m, round(sum(ol.amt)/1e6,1) gross_m,
  round(coalesce(sum(r.rc),0)/1e6,1) later_returns_m, round(100*sum(ol.amt)/t.tgt) gross_ach,
  round(100*(sum(ol.amt)-coalesce(sum(r.rc),0))/t.tgt) ach_net_of_returns
from t join ol on ol.terr=t.terr and date_trunc('quarter',ol.od)=t.qs left join rloc r on r.oid=ol.order_id
where t.terr like 'BR-S%' and t.qs in (date '2025-07-01', date '2025-10-01') group by t.terr, t.qs, t.tgt order by 2,1;
```

BR-S, BRL millions, returns counted against the quarter of the original order:

| Quarter | Target | Gross | Later returns | Gross achievement | Achievement net of later returns |
|---|---|---|---|---|---|
| FY25 Q3 (Apr to Jun 2025) | 55.3 | 56.0 | 0.4 | 101% | 101% |
| **FY25 Q4 (Jul to Sep 2025)** | 199.3 | 267.9 | 47.6 | **134%** | **111%** |
| **FY26 Q1 (Oct to Dec 2025)** | 154.6 | 162.1 | 22.9 | **105%** | **90%** |

By territory:

| Territory | FY25 Q4 gross, net | FY26 Q1 gross, net |
|---|---|---|
| BR-S01 | 135%, 114% | 114%, 99% |
| BR-S02 | 146%, 118% | 106%, 85% |
| BR-S03 | 135%, 108% | 110%, 96% |
| BR-S04 | 123%, 101% | **90%, 81%** |

- About BRL 70.5M of the BRL 430M of orders in those two quarters came back (16%).
- On gross, FY25 Q4 is above the 130% cap in three of the four territories (S01 135%, S02 146%, S03 135%); net of later returns none is. FY26 Q1 BR-S04 is at the threshold on gross (90%) and at 81% net.
- I have **not** computed payouts: the pack gives only the 90% start and the 130% cap, not the formula between them.
- Returns are attributed to the quarter of the original order and counted at the credit value in BRL; returns whose original order predates 1 Jul 2024 are not relevant here. Sales include the 59 negative lines and exclude exact duplicates.
- This is what a Net sales view would show; it does not say what the right metric for incentives is, which is your call.

## Follow-up summary

| # | Check | Verdict | One line |
|---|---|---|---|
| F1 | Non-exact duplicates | Refuted as material | 5 pairs in sell-in, USD 100K in all history (0.012% of FY26); 0 in returns |
| F2 | BR-S against BR-C | Partly | Sep is a seasonal peak in both (BR-S 113K, BR-C 102K). BR-C scans fell 6% in Sep 2025, BR-S 45%; BR-S relative weakness starts in Aug 2025 |
| F3 | Brazil Aug receivables | Not carried forward; provenance unexplained | 0 of 30 non-zero rows identical to July, but the log shows no successful Brazil load after 31 Jul |
| F4 | H9 targets | Partly confirmed | Three of four BR-S territories: FY26 target within 3% of FY25 actual. S03 +75%. FY26 Q4 target 9% below the FY25 Q4 surge |
| F5 | H10 ratio ranking | Refuted | Spearman +0.36 (wrong direction, n=15, not significant). Every distributor returned 9% to 26% |
| F6 | Own question | Answered | Q4 FY25 134% gross becomes 111% net of later returns; Q1 FY26 105% becomes 90% |
