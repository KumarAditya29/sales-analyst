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
