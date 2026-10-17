# Backend plan: governed sales analyst

## Context
`notes/problem.md` names the core problem: stock is measured and paid at gross sell-in, and nobody sees whether it sells through. The bill comes later as returns booked in another quarter (BR-S: about USD 11.8M back in Feb to Apr 2026; FY25 Q4 is 134% gross but 111% net of later returns). `notes/options.md` picks B (governed analyst) with C (sell-through vs control) and D (achievement net of later returns) as named metrics, plus E (one view per distributor for pending credits). The old bot failed on untrusted numbers (38.7% of thumbs-down were about numbers or definitions) and on not answering (44.3% got no answer). So the backend must make wrong numbers structurally impossible: the LLM only picks a metric, code writes the SQL, and access, freshness and definitions travel with every answer.

Decisions made (Kumar, this session):
- Two owner definitions (Sales, Return rate, Active distributor): **show both, labelled**, with the gap.
- Sales M01 across currencies: **one local row per currency plus a USD total**, labelled "converted for comparison, not M01".
- Sell-through control: **own prior year AND regional peers**. Flag only when both fall.
- Stale or unverified data: **answer with a loud warning**. Cut the period label to the real data-through date.

## Architecture (request flow)
`POST /ask {user_id, question}` → access.resolve(user) → mapper (Gemini, structured JSON: metric ids, period token, filters, group_by, or clarify/unsupported) → pydantic validation against the catalog → periods.resolve (deterministic, fiscal Oct–Sep) → access.check(metric domains, grain, amounts) → compiler (YAML → SQL with scope predicates injected) → sql_guard.validate → db.run (read-only, row limit) → freshness.for(tables, regions in scope) → Answer object. Undefined, ambiguous-and-unresolvable or denied requests → request log.

The LLM never sees rows and never writes SQL or numbers. The answer sentence comes from a template filled with SQL results.

## Files
```
backend/
  pyproject.toml            fastapi, uvicorn, duckdb, pydantic>=2, pyyaml, sqlglot, google-genai, python-dotenv; dev: pytest, httpx
  app/
    config.py               env via python-dotenv: GEMINI_API_KEY, GEMINI_MODEL, WAREHOUSE_PATH, ROW_LIMIT (never logs the key)
    db.py                   duckdb.connect(path, read_only=True); SET enable_external_access=false; timeout; fetch with row cap
    semantic/
      base.yaml             cleaning CTEs (below), each with a name, SQL, source tables, and the rule it implements
      metrics.yaml          governed metrics (below)
      catalog.py            pydantic models; loads and validates both YAMLs at startup (unknown CTE, dim or domain = startup error)
      compiler.py           MetricQuery + Scope → (sql, params). Pulls only the CTEs a metric needs, so the SQL shown is self-contained and re-runnable
      periods.py            "FY26 Q1", "last quarter", "this season", "Sep 2025", "YTD" → [start, end]; anchored to data as-of, not wall clock
    mapper/
      schema.py             MapperOutput: kind (metric|clarify|unsupported), metric_ids, period_token, filters, group_by, clarify_question, reason
      gemini.py             google-genai client, response_schema=MapperOutput, temperature 0; prompt = catalog (ids, names, synonyms, dims) only
      fake.py               deterministic stub for tests and for running without a key
    guard/
      sql_guard.py          sqlglot (duckdb dialect): one statement, SELECT/WITH only; tables ⊆ allowlist ∪ CTE names; deny table functions
                            (read_csv, read_parquet, glob, …), ATTACH/COPY/PRAGMA/SET/INSTALL; LIMIT enforced or appended
    access/
      permissions.py        loads pack/data/permission_matrix.csv + users_and_roles + distributors.kam_user_id
                            → Scope per (user, domain): global | region | sub_region | territory | distributors | none,
                            plus flags: amounts_allowed, distributor_grain_allowed, loyalty_schemes_only
    freshness.py            table_load_log: latest Success max_business_date per (table, region), failures since then;
                            cross-checked with actual max business date in the table; F3 rule marks BR receivables 2026-08-31 unverified
    answer.py               Answer model + template sentence
    requests_log.py         append-only JSONL at backend/var/requests.jsonl (warehouse is read-only); also audit log of every ask
    main.py                 FastAPI: POST /ask, GET /metrics, GET /users (role switcher), GET /distributors/{id}, GET /requests, GET /freshness
  tests/                    see Verification
```
Add `backend/var/` to `.gitignore`. `WAREHOUSE_PATH` goes in `.env.example`.

## Cleaning CTEs in `base.yaml` (rules from data-profile §11 and findings Method)
| CTE | Rule |
|---|---|
| `si` | `select distinct * from sell_in_orders` (252 exact copies) |
| `si_c` | join distributors: territory = home territory, region, sub_region (via territories). Fixes the 1,298 legacy or malformed codes; booked `territory_code` is never used for grouping |
| `fxm` | monthly average `local_per_usd` per currency (Finance rule; avoids 4,603 weekend lines and 5 BRL holiday gaps) |
| `si_usd` | USD at order-month and invoice-month rates; USD lines not converted |
| `si_pos` / `si_neg` | positive lines (Sales M01 per its formula `quantity > 0`) / negative lines (returns in Net sales) |
| `rt`, `rt_usd` | dedup returns (19), home territory, USD at return month |
| `sc_usd` | credits with region, issue lag, USD at accrual month; cancelled excluded where the metric says so |
| `scans_t` | dealer_scans → dealers → home territory; enrolled dealers only |
| `tgt` | targets per territory, quarter, category |
| `ar` | receivables_aging with region, USD at snapshot month |

Scope predicates are applied to `si_c`, `rt_usd`, `sc_usd`, `scans_t`, `tgt`, `ar` inside the CTEs, so no metric can skip them.

## Metrics to build first (v1)
Each entry in `metrics.yaml`: id, name, owner, definition (verbatim from metric_definitions.csv or docs 03/04), source ref, formula (SQL over CTEs), date_basis, currency_rule, domains, needs_amounts, allowed dims (region, sub_region, territory, distributor, category, product, month, quarter), synonyms, caveats, `pair_with` (for show-both).

| # | id | Owner, source | Why first | Golden check (from findings) |
|---|---|---|---|---|
| 1 | `sales_gross` | Sales Ops M01 | Most asked; base of targets and incentives | BR-S FY25 Q4 BRL 267.9M ±0.1 (F4) |
| 2 | `net_sales` | Finance M02 | Pairs with 1; the 9.3% gap | FY2026 total USD 508.4M, BR 146.48M (H7) |
| 3 | `target_achievement` | Sales Ops M04 | What TMs and RMs review | BR-S FY25 Q4 134%, FY26 Q1 105% (F4) |
| 4 | `achievement_net_of_later_returns` | Proposed (D), labelled "not an official definition, pending Sales Ops sign-off" | Exposes the core problem | BR-S FY25 Q4 111%, FY26 Q1 90%; BR-S04 FY26 Q1 81% (F6) |
| 5 | `sell_through_ratio` | Loyalty M07, plus control: prior year same weeks and regional peers (other sub-region if one exists, else rest of region) | Exposes the core problem (C) | BR-S Sep 0.61→0.22, BR-C 0.56→0.54 (F2) |
| 6 | `return_rate_season` / `return_rate_period` | Sales Ops M05 / Finance M06 (show both) | Asked in reviews; two definitions | BR-S Aug 2025 order-month rate 20.5% (H3) |
| 7 | `returns` | value and packs by reason | Supports 4 to 6 | BR-S Feb–Apr 2026 USD ≈11.8M, 93.0% unsold or overstock (H3) |
| 8 | `credits_pending` | Finance policy doc 04 (30-day rule) | E view, second problem | 111 pending (IN 97, BR 14), all >30 days (H5) |
| 9 | `credit_issue_days` | Finance policy doc 04 | E view | 23.5% within 30 days; IN median 77 (H5) |
| 10 | `overdue` / `disputed` | Finance M08 | E view | 12 distributors disputing, USD 0.86M (H5) |

Later, not v1: `active_distributor` (M09/M10 pair), quarter-end loading share (H4). M03 (old bot) is listed in the catalog as **deprecated** so a question that maps to it gets an explanation, not a number.

Show-both rule: when the mapper returns a bare concept with a `pair_with` partner (sales, return rate), the compiler runs both and the Answer carries two labelled results plus the gap.

Currency rule for `sales_gross`: grouping always includes currency; if more than one currency is in the result, add a USD total row flagged `converted_for_comparison: true`.

## Access (enforced in code)
- Domains per metric: sales_gross/net_sales → sell_in (+ returns, schemes_credits for net); achievement → sell_in + targets; sell_through → dealer_scans + sell_in; credits → schemes_credits; overdue → receivables.
- Resolution: specific (role, domain) row overrides `*`; no row = no access (doc 07 rules). Scope values from the user's region, sub_region or territory, or KAM distributors.
- Special cases from the matrix notes: CDO aggregates only (no distributor grain, no receivables); Field Agronomist and Loyalty PM quantities only (amount metrics denied, packs allowed); Loyalty PM loyalty schemes only; Sales Ops Analyst no receivables; BI Analyst denied for business questions with the matrix note quoted (assumption, logged in `notes/assumptions.md`).
- Sell-through peers: a TM can see own territory only, so the peer comparison returns **only the peer ratio**, never peer volumes. This needs a scoped aggregate exception, written down as an assumption for you to confirm at review.
- Every denial says which rule (role, domain, scope) applied and is logged.

## Answer object
```
status: answered | clarify | declined | denied
sentence            template text, numbers from results only
results[]           {metric_id, rows, unit, currency, converted_for_comparison}
definitions[]       {id, name, owner, definition, formula, date_basis, currency_rule, official: bool}
period              {label, start, end, cut_to (data-through date if earlier)}
filters             user filters + scope applied (e.g. "territory = BR-S01 (your territory)")
freshness[]         {table, region, data_through, last_success_load, failed_since, status ok|stale|unverified, warning}
sql                 compiled SQL (exactly what ran) + params
caveats[]           from the metric YAML (e.g. "scans cover enrolled dealers only, 91 of 143 in BR-S")
request_id          set when logged to the data-team request log
```
Stale rule: a region is stale when its data_through is more than 2 days behind the extract date (30 Sep 2026); Brazil shows 20/21 Sep and 149 failed loads.

## Data-team request log
JSONL row: id, timestamp, user_id, role, question, reason (`undefined_metric` | `ambiguous` | `denied` | `period_unavailable` | `mapper_error`), mapper output, status `open`. Triggered by `unsupported` from the mapper, catalog mismatch, unresolvable period, or a mapper parse failure. The reply says "I don't have a governed definition for X. Logged as request R-0012 for the data team." `GET /requests` lists them.

## Build order (approved with changes, 17 Oct 2026)
Rules: commit after every step with a short message; update `notes/PROGRESS.md` at the end of every step; if anything in the plan turns out wrong against the data, stop and tell Kumar instead of working around it.

1. Skeleton: pyproject, config, read-only db, health route; pytest runs.
1b. One live Gemini call with a trivial prompt to check GEMINI_MODEL works (the key is never printed).
2. `base.yaml` + catalog loader; tests on the cleaning (252 dupes gone, 0 unresolved territories, 0 null USD values).
3. Compiler + metrics 1 to 3; golden tests.
4. Period resolver + real Gemini mapper + clarify/decline + request log.
5. SQL guard; injection and allowlist tests.
6. Access from permission_matrix.csv; tests over all 100 users. Start `notes/assumptions.md` with the TM sell-through decision.
7. Freshness from table_load_log; BR stale, BR Aug receivables unverified.
8. Answer object + `POST /ask`; show-both and currency rules.
9. Metrics 4, 5, 7, 8; golden tests.
10. Overdue/disputed (10) + `GET /distributors/{id}` (E view), access-checked.
11. Metrics 6 (return_rate pair) and 9 (credit_issue_days).

TM sell-through rule (decision for Kumar to confirm, recorded in `notes/assumptions.md`): a TM gets own territory, own prior year, and a peer **ratio only**, aggregated over at least 3 peer territories, never peer volumes. With fewer than 3 peers, no peer ratio is shown.

The eval harness (governed vs naive text-to-SQL baseline) is a separate plan, after this one.

## Verification
- `cd backend && pytest`:
  - `test_metrics.py`: every golden check in the table above, compared within rounding.
  - `test_sql_guard.py`: rejects DROP/INSERT/ATTACH/COPY/PRAGMA, `read_csv('...')`, multiple statements, comment tricks, non-allowlisted tables; appends LIMIT.
  - `test_access.py`: TM BR-S01 asking about BR-S02 → denied; Field Agronomist asking for sales value → denied, packs → allowed; KAM sees only kam_user_id distributors; CDO receivables → denied; RM BR-South cannot see BR-C; for every user and every metric, the compiled SQL contains the scope predicate.
  - `test_freshness.py`: BR sell_in through 2026-09-21 by log and 2026-09-20 by table, flagged stale; NA ok.
  - `test_mapper.py`: fake client; invalid JSON → logged `mapper_error`; unknown metric → `undefined_metric` request; "sales" → both definitions.
  - `test_api.py`: `/ask` end-to-end with the fake mapper; the Answer has every required field.
- Manual: `uvicorn app.main:app`, then curl `/ask` as U-ids for a BR-S TM, an India RM and the CDO with "how did BR-S do against target in FY25 Q4", and check the numbers against F6. One live Gemini call with a Hindi or Portuguese question, to confirm the mapper copes with non-English (28.7% of old bot questions).
