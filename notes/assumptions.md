# Assumptions and decisions to confirm

Status: **Decided** = Kumar decided it. **To confirm** = I assumed it to keep building; change it if wrong.
Every item says where it is enforced, so a change is a small edit.

## A. Access control (step 6)

| # | Assumption | Why | Where | Status |
|---|---|---|---|---|
| A1 | **TM sell-through.** A Territory Manager gets own territory, own prior year, and a peer **ratio only**, aggregated over at least 3 peer territories, never peer volumes. With fewer than 3 peers, no peer ratio is shown. | The matrix gives TMs "Own territory" only, so peers must not leak. A ratio over 3+ territories hides any one territory's volume. NA and EU have 8 territories each; BR has 4+4; IN has 4+6, so peers exist everywhere. | To build in step 9 (`sell_through_ratio`). `domain_access().territories` already tells the metric which territories the user may see. | **Decided** (Kumar, 17 Oct 2026). Confirm the threshold of 3 when the metric is built. |
| A2 | A **specific (role, domain) row overrides the `*` row**; no row means no access. | Doc 07: "A role with no row for a data domain has no access to it. `*` means all domains unless a more specific row says otherwise." CDO: `*` Global but receivables None. | `AccessPolicy._row` | **Decided** (Kumar, 17 Oct 2026) (matches doc 07) |
| A3 | **BI Analyst is refused every business question.** | Matrix note: "Service access for maintenance. Not for business questions." The row says Global, so I read the note as a block, not a grant. | `business_questions_allowed`, parsed from the note text | **Decided** (Kumar, 17 Oct 2026) |
| A4 | **CDO "aggregates only" = no distributor grain** (grouping or filtering by distributor is refused). Territory, region and period splits are allowed. | Matrix note: "Aggregates only in BI. No distributor-level credit data." Doc 07: "Global aggregates". | `DomainAccess.aggregates_only` | **Decided** (Kumar, 17 Oct 2026) |
| A5 | **"Quantities only" roles (Field Agronomist, Loyalty Program Manager on sell-in) are refused any metric flagged `amounts: true`.** To serve them, a governed metric **`sales_packs`** is added: sell-in quantity (packs), same cleaning rules (dedup, home territory), same scope rules, flagged `amounts: false`, so quantity-only roles can ask about packs. | A metric either is an amount or is not, so stripping the amount from `sales_gross` would be a different, undefined metric. Packs is the quantity those roles are allowed to see. | `metrics.yaml: amounts`, `authorize`. **`sales_packs` is built (step 9a).** A refusal for these roles now also says "You can ask about Sales (packs) instead." | **Decided** (Kumar, 17 Oct 2026): add `sales_packs` in step 9. |
| A6 | **Loyalty Program Manager sees credits with `scheme_type = 'Loyalty'` only.** | Matrix note "Loyalty schemes only". The data has one loyalty type, `Loyalty` (e.g. "Loyalty scan bonus FY2026"). | predicate on `schemes_credits` | **Decided** (Kumar, 17 Oct 2026) |
| A7 | **A question that reaches outside the user's scope is refused with a reason, not silently narrowed.** A TM asking for BR-South, or an RM asking for "Brazil", is told what they can see. | A narrowed answer reads as the whole answer. A sub-region or region total would also disclose other territories' numbers. | `_implied_territories`, `authorize` | **Decided** (Kumar, 17 Oct 2026) |
| A8 | **A user with no value for the attribute their scope needs gets no rows** (predicate `false`), never a wider scope. The answer layer must say "no data in your scope" rather than show a zero. | Fail closed. Today every user has the attributes their role needs (tested). | `domain_access` | **Decided** (Kumar, 17 Oct 2026) |
| A9 | **KAM filters only narrow.** A KAM filtering by region or territory still sees only assigned distributors. | KAM scope is by distributor, not by place, so there is no place to deny against. | `authorize` skips the territory check when `territories is None` | **Decided** (Kumar, 17 Oct 2026) |
| A10 | The matrix `notes` column is **parsed for four phrases** ("quantities only", "aggregates only", "loyalty schemes only", "not for business questions"). | The CSV is the source of truth, so the rules are not copied into code. A test pins the result per role, so a CSV edit that breaks parsing fails loudly. | `_flags`, `test_access.py` | **Decided** (Kumar, 17 Oct 2026) |
| A11 | **Weather is a matrix domain with no metric yet.** Resolved and tested, not used in v1. | Nothing in the chosen scope needs weather. | | Deferred |

## B. Decisions already made (from the planning session, for the record)

| # | Decision | Status |
|---|---|---|
| B1 | Plain "sales", "return rate" or "active distributor" shows **both owner definitions side by side**, labelled, with the gap. | Decided |
| B2 | Sales across currencies shows **one local row per currency plus a USD total** labelled "converted for comparison, not M01". Target achievement is never summed across currencies: the pack defines no rate for targets. | Decided (achievement reading confirmed by Kumar, 17 Oct 2026) |
| B3 | Sell-through is compared with **own prior year and regional peers**; flagged only when both fall. | Decided |
| B4 | Stale or unverified data: **answer with a loud warning**, and cut the period label to the real data-through date. | Decided |
| B5 | DuckDB runs **single-threaded** so a re-run of the shown SQL gives the same digits. | Decided (Kumar, 17 Oct 2026) |

## C. Modelling assumptions

| # | Assumption | Evidence |
|---|---|---|
| C1 | Relative periods ("this quarter", "last month") are anchored to the **data as-of date, 30 Sep 2026**, not today's date. | Extract date in CLAUDE.md. |
| C2 | A question with **no period gets a clarifying question**, never a default. | CLAUDE.md: "Never guess." |
| C3 | Periods that start before **1 Jul 2024** or after the as-of date are declined and logged (`period_unavailable`). | The warehouse starts 1 Jul 2024. |
| C4 | Target achievement needs **whole fiscal quarters** (targets are quarterly). A partial quarter is refused rather than compared with a full-quarter target. | `targets` has one row per quarter. |
| C5 | Net sales counts negative invoice lines as returns, per Finance policy (doc 04), and Sales (M01) excludes them (`quantity > 0`). | M01 and M02 formulas. Checked: positive-line Sales equals F4's all-line figure at one decimal. |
| C6 | The mapper (Gemini) is untrusted: it can only name a metric id, a period spec, dimensions and filter values from fixed lists. Anything else is a clarification or a decline. | `mapper/validate.py` |

## D. Freshness (step 7)

| # | Assumption | Why | Status |
|---|---|---|---|
| D1 | **Stale = a daily table loaded through more than 2 days before the extract date.** | Healthy regions sit at 1 day behind (29 Sep). Brazil is 9 days behind. | **Decided** (Kumar, 17 Oct 2026) |
| D2 | **Receivables are monthly: they should reach the last month end whose load has run**, with the load on the 9th of the month (inferred from the log: 9 Jul, 9 Aug, 9 Sep). On 30 Sep that is 31 Aug. | Table_load_log shows exactly three receivables loads, all on the 9th. | **Decided** (Kumar, 17 Oct 2026) |
| D3 | **The load log decides how far data is loaded, not the table's latest date.** Returns and credits are lumpy (EU's last return is 8 Sep while its load reaches 29 Sep), so a table-date test would flag healthy regions. | Findings H6 and data-profile section 9. | **Decided** (Kumar, 17 Oct 2026) |
| D4 | **Rows dated after the last successful load are `unverified`.** This catches Brazil's 31 Aug receivables (34 rows, no successful load after 31 Jul) and nothing else. | Findings F3. A test pins that it is the only case. | **Decided** (Kumar, 17 Oct 2026) |
| D5 | **A freshness problem is a blocker for an answer only if the asked period reaches past the verified data.** Otherwise it is shown as a note. | A Brazil question about April to June is not affected by missing September data. | **Decided** (Kumar, 17 Oct 2026) |
| D6 | Exchange rates and weather are global feeds and reported under GLOBAL. They are fresh today (29 Sep). | table_load_log | Info |

## E. Answer behaviour (step 8)

| # | Assumption | Why | Status |
|---|---|---|---|
| E1 | **Show-both is decided by the question text first, the mapper's `bare_concept` flag second.** A bare English term ("sales"; "return rate" and "active distributors" once those metrics exist) with no qualifier (gross, net, Sales Ops, Finance) always shows both definitions, whatever the flag says. A qualifier always shows one. Questions in other languages, where the text check cannot tell, follow the flag. | B1 says plain "sales" shows both. The LLM must not be the only thing deciding how many definitions appear. | `bare_terms` and `qualifiers` per metric in `metrics.yaml`, `mapper/bare.py`, `tests/test_bare.py`. **Limit:** only English wording is checked; "return rate" and "active distributors" have no metric yet, so the mechanism is tested on stand-ins. | **Decided** (Kumar, 17 Oct 2026) |
| E2 | If the partner definition cannot be shown (role lacks access, or the split is not defined for it), **the answer shows the primary one and says why the other is missing**, instead of refusing. | Half an answer with the reason is more useful than none. | To confirm |
| E3 | **A refused (out of scope) question is logged in the data-team request log with reason `denied`.** | The plan lists `denied` as a log reason. It lets the data team see which scopes people keep hitting. It also records who tried to read what, so it should be reviewed. | **Decided** (Kumar, 17 Oct 2026) |
| E4 | **A user-fixable problem is a clarification, not a refusal and is not logged**: missing period, unknown place, partial quarter for target achievement. | CLAUDE.md: ask, or decline and log. | Decided in the plan |
| E5 | **A quota error from the language model is not a data-team request.** It returns an error and is not logged there; other mapper failures are logged as `mapper_error`. | Quota is an operations matter. | To confirm |
| E6 | **Targets are not load-tracked** (no row in table_load_log), so an achievement answer reports the freshness of sales only. | The log covers 7 tables and targets is not one. | Info |
| E7 | Answer numbers are formatted in code (M, B, one decimal); the table rows keep full precision. | Display only. | Info |
| E8 | **Logging stays automatic; "Tell the data team this matters" escalates.** Undefined-metric, period-unavailable, denied and mapper-error answers are logged when they happen (the log is rule 2 in notes/options.md: unmet demand is a signal). The button calls `POST /requests/{id}/escalate`, which sets `escalated` and `escalated_at` on that record and creates no new one. Only the user who asked can escalate (403 otherwise); doing it twice keeps the first time; `GET /requests?escalated=true` lists them. | The background log mixes questions people tried once with ones they need answered. The flag separates the two without making logging depend on a click. An owner-only rule stops one user raising another's request. | `requests_log.escalate`, `main.escalate_request`, `tests/test_api.py` | **Decided** (Kumar, 17 Oct 2026) |

## F. Sell-through (step 9d)

| # | Assumption | Why | Status |
|---|---|---|---|
| F1 | **Peers**: if the region has another sub-region, a territory's peers are all territories of the other sub-regions (BR-S01 against BR-C01 to BR-C04); NA and EU have one sub-region, so peers are the other territories of the region. A group of territories gets a peer ratio only if none of its peers is itself in the group (so none for a whole region, or for "everything"). | F2 used BR-C as the control for BR-S. A peer inside the group would compare it with itself. | To confirm |
| F2 | **Early warning: option A.** For a whole sub-region that has peers, the answer shows its **rank among those sub-regions (e.g. "1 of 4") and its lead over the next one, with no flag.** For territories, and for NA and EU (no peer sub-region), it shows the ratio, own prior year and peer comparison and **no rank**. The per-territory alert is dropped. **No thresholds exist, and none were tuned to the BR-South case.** | The backtest (notes/research.md) showed a thresholded flag is noisy (27% of territory-months at 20/20) and any threshold chosen after seeing BR-South is circular. A rank needs no threshold. | **Decided** (Kumar, 17 Oct 2026) |
| F8 | **How the rank is computed.** Combined gap = the milder of (a) the % fall of the ratio against a year earlier and (b) the points by which that fall exceeds the peers' fall. A sub-region ranks badly only if both are bad. Rank 1 = furthest behind; "lead" = how many points worse than the next one. Ranks cover the four sub-regions with peers (BR-South, BR-Center, IN-North-Central, IN-West-South). I chose the milder-of-two score, not the plain sum, because the sum ranked BR-Center worst in Aug 2026 although its own ratio rose 36% (its peers rose more); both score BR-South worst in Aug, Sep and Oct 2025. | Documented in research.md. The choice was made on that failure, not on BR-South's result. | **Decided** (Kumar, 17 Oct 2026) |
| F9 | **The rank is computed only among sub-regions inside the user's own scope** (the stricter option). Global roles rank all four sub-regions that have peers; a region-scoped role (Sales Ops, Regional Finance, Loyalty) ranks the two in its region ("1 of 2"); a manager who sees one sub-region gets **no rank**. A rank also needs the whole sub-region in scope and at least two ranked sub-regions. The peer *ratio* comparison (decision A1) is unchanged: a manager still sees the ratio of their peer territories, aggregated, never volumes. | Without this an RM could infer another region's combined gap from their own score and the lead. | **Decided** (Kumar, 17 Oct 2026) |
| F3 | **Prior year = the same dates one calendar year earlier** (29 Feb becomes 28 Feb). Periods over 366 days are refused. | F2 compared Sep 2025 with Sep 2024. | To confirm |
| F4 | **Scans are matched to sell-in by window, not by order**: scans with `week_start` inside the dates over packs with `order_date` inside the dates. A week that straddles a month end counts in the month it starts. | Same basis as F2 and M07 ("scan week vs order date"). It makes single months noisy. | To confirm |
| F5 | **A month split is allowed for sell-through only, and has no rank.** `group_by month` runs one window per calendar month (the first and last clipped to the asked dates). Each month has its own year-earlier window and its own peer ratio, as in F3 and F4. Other splits stay region, sub-region or territory. The rank (F2, F8, F9) is one figure for the whole period asked, so it is shown only when the question has a single window. Every month-split answer says that single months are noisy. | Kumar asked for own and peer series by month so the chart can show the pattern. A rank per month would mean twelve rankings of four noisy numbers. Summed over the months, scans and packs equal the single-window figures (tested). | `windows_sql` in `compiler.py`, `windowed` and `caveats_by_dim` in `metrics.yaml`, `tests/test_sell_through.py` | **Decided** (Kumar, 17 Oct 2026) |
| F6 | **The peer aggregation may read data the user cannot see, because only the ratio leaves it** (decision A1). The compiler refuses any metric that touches unscoped data unless it is flagged for it. | A TM cannot see BR-C, and the comparison needs BR-C. | Decided (A1) |
| F7 | **The denominator is all sell-in of the territory** (positive lines), not only sell-in to distributors whose dealers are enrolled. | F2 did it this way. Scans cover enrolled dealers only (91 of 143 in BR-S), so the ratio understates true sell-out. | To confirm |

## G. Return rate and credit issue time (step 11)

| # | Assumption | Why | Status |
|---|---|---|---|
| G1 | **Season for the Sales Ops return rate (M05).** **BR = Jul to Oct only** (the "smaller peak Jan to Feb" is not a season). **EU and IN: each of their two listed windows is its own season, two a year** (EU Feb to Apr and Aug to Oct; IN May to Jul and Oct to Nov). NA = Dec to Apr, one season spanning the year end ("2025/26"). **Orders outside every window belong to no season, are left out of the rate, and every answer says so** (35 to 64% of a region's packs fall inside the windows). Returns are counted against the season of the original order, up to the extract date, so recent seasons are provisional. The windows are hard-coded and a test pins them to the text of `regions.main_sell_in_months`. | M05: "a season is the main sell-in window for the region". The choice changes the number: BR-South 2025 is 18.3% on Jul to Oct alone and 14.7% with Jan to Feb. | **Decided** (Kumar, 17 Oct 2026) |
| G2 | **The Finance return rate keeps Sales (M01) by order date as its denominator, as the M06 formula says.** Doc 04 could also mean Finance's gross invoiced sales by invoice date; the two differ by 0.1% to 2.0% by region in FY2026 (findings H7: BR 173.60 vs 170.14, EU 124.27 vs 124.07), which would move Brazil's rate from 7.6% to 7.4%. **That sensitivity is stated as a caveat on every Finance return-rate answer.** | The M06 formula in `metric_definitions.csv` names M01. | **Decided** (Kumar, 17 Oct 2026) |

