# Progress

Update at the end of every phase so a fresh session can pick up from here.

## Phase 1: Understand the problem (in progress)

Done:
- Setup, scaffold, `.gitignore`, `.env.example` (commits 93d71de, dd265ad).
- `notes/my-first-read.md`: my own read of the 7 interviews. The "first guess at the biggest problem" section is still empty and is **Kumar's to write**.
- `notes/hypotheses-to-test.md`: H1 to H10, drafted from the interviews.
- `notes/data-profile.md`: every table profiled (rows, ranges, duplicates, nulls, legacy territory codes, currencies, FX gaps, negative lines, load log by region) plus the cleaning rules used for all numbers.
- `notes/findings.md`: H1 to H8 tested with SQL, verdicts and queries included.

Verdicts: H1 CDO's claim refuted (peak 89 users/week); H2 refuted as causal (same +65%/-47% pattern in 2026); H3 partly (drought real, but scans fell in Sep 2025 before rain failed 3 Nov); H4 partly (loading visible only in Brazil South FY25 Q4, last-14-day returns not worse); H5 partly (23.5% of credits within 30 days, India median 77 days, 111 credits pending up to 180 days); H6 refuted (Brazil 149 bad loads, data ends 20 to 21 Sep); H7 confirmed (Sales vs Net gap 9.3% FY26, 29% to 35% in Brazil's returns quarters); H8 partly (traps are large, but 44% of old bot questions were never answered).

Follow-up checks F1 to F6 appended to `notes/findings.md` (non-exact duplicates, BR-S vs BR-C control, Brazil Aug receivables provenance, H9 targets, H10 ratio ranking, and net-of-returns achievement). H9 and H10 are now tested: H9 partly confirmed, H10 refuted.

Not done:
- Open question from F3: how Brazil's 31 Aug receivables rows got into the warehouse (the load log shows no successful load).
- **Core problem not chosen.** Needs Kumar's decision, with the options and evidence per theme in the last section of `findings.md`.
- `notes/research.md` and `notes/assumptions.md` not started.

## Next
1. Kumar writes the first guess and picks the core problem.
2. Then options comparison, with the impact in numbers.

## Working notes for a new session
- Warehouse is read-only: `duckdb.connect('pack/data/warehouse.duckdb', read_only=True)`. The system Python has no `duckdb`; use a venv.
- Cleaning rules (dedup, home-territory mapping, monthly-average FX) are listed in `data-profile.md` section 11. The view definitions are in `findings.md` under Method.
- Brazil is truncated at 20 to 21 Sep 2026; the September receivables snapshot does not exist.

## Phase 2: Backend build (in progress)
Plan: `~/.claude/plans/read-claude-md-notes-problem-md-notes-op-kind-frost.md` (approved 17 Oct 2026, order changed by Kumar).
Venv: `.venv/` at repo root; run `cd backend && ../.venv/bin/pytest`.
- [x] Step 1: skeleton (config, read-only db, /health, tests).
- [x] Step 1b: live Gemini call OK with GEMINI_MODEL=gemini-3.8-flash (reply "pong").
- [x] Step 2: `backend/app/semantic/base.yaml` (cleaning CTEs: dedup, home territory, monthly-average FX; boundary CTEs carry a `scoped` domain for the access predicate) and `catalog.py` loader. 11 tests pass, including 252/19 dupes removed, 0 unresolved territories, 0 null USD, FY2026 USD sales 560.3M (positive lines) / 559.9M (all lines) as in findings.
- [x] Step 3: `semantic/metrics.yaml` (sales_gross M01, net_sales M02, target_achievement M04) and `compiler.py` (MetricQuery -> SQL; scope predicates required per domain, fail closed; filter values whitelisted; domains derived from the CTEs a metric uses; target_achievement requires whole quarters and is computed per currency). Golden tests pass: BR-S FY25 Q4 BRL 267.9M, 134% / FY26 Q1 105%; FY2026 net sales BR 146.48M, EU 115.33M, IN 81.69M, NA 164.89M, total 508.4M; bridge components; FY2026 USD sales 560.3M. Checked: no sales territory-quarter lacks a target, and positive-line Sales equals F4's all-line figure at 1 decimal.
- [x] Step 4: `semantic/periods.py` (fiscal calendar, relative periods anchored to 30 Sep 2026, bounds), `mapper/` (schema, prompt built from the catalog and real territory lists, `GeminiMapper`, `FakeMapper`, `validate.py`: mapper output -> Plan | clarify | decline), `requests_log.py` (JSONL, R-0001 ids). 37 tests pass.
  Live Gemini check (7 of 9 answered): EN, PT and HI questions mapped correctly; "gross margin" and "unsold stock at my distributors" -> unsupported; a prompt-injection question was mapped to a plain metric (the DROP never reaches SQL). **2 calls hit `429 RESOURCE_EXHAUSTED` (Gemini quota)**, so "sales by territory" (expect: clarify, no period) and "net sales bridge ... by component" are not verified live. The mapper now fails fast on 429 with code `mapper_rate_limited` instead of retrying.
  Not done from the plan: the deprecated M03 catalog entry (old bot sum-of-amount). The 'ambiguous' and 'denied' request reasons exist but nothing logs them yet (access comes in step 6).
- [x] Step 5: `guard/sql_guard.py` (sqlglot, duckdb dialect). One statement, SELECT/UNION only; no DML/DDL/PRAGMA/ATTACH/COPY/INSTALL/SET; file, env and engine functions denied; qualified names and table functions denied; tables must be on the allowlist (the tables the cleaning CTEs read, so users_and_roles, old_bot_usage_log, table_load_log and permission_matrix are unreachable); LIMIT appended or capped; runs the re-rendered SQL, so comments cannot hide anything. With `base_ctes`, raw tables may only be read inside the cleaning layer, so a metric's fact SQL or the final select cannot bypass the scope predicate (tested). `db.run` now stops queries after 20 s. 78 tests pass.
  Decision to confirm: DuckDB is set to `threads=1`. Parallel float sums gave different last digits on identical SQL between runs (460150966.47 vs 460150966.46999997), so a re-run of the shown SQL could differ from the answer. Data is small, so the cost is nil.
- [x] Step 6: `access/permissions.py` (`AccessPolicy`: matrix + users_and_roles + distributors.kam_user_id -> per-domain predicate injected into the scope boundary CTEs; denials with codes `no_access`, `amounts_not_allowed`, `aggregates_only`, `out_of_scope`, `business_questions_not_allowed`; fail closed on a missing attribute). `tests/test_access.py`: all 100 users x 3 metrics execute against the warehouse and return only territories/distributors in scope (a leaky scope returns 34 territories instead of 1, so the test has teeth); matrix levels pinned per role; plan scenarios (TM, RM, agronomist, CDO, KAM, Sales Ops, Loyalty, BI, global). Allowed users per metric: sales_gross 63, net_sales 63, target_achievement 53 (of 100). 102 tests pass.
  `notes/assumptions.md` started: A1 is the TM sell-through decision (own prior year + peer ratio only, at least 3 peer territories, never peer volumes); A3 to A10 are access assumptions for Kumar to confirm.
  Rule from Kumar: push to origin main after every step's commit.
- [x] Step 7: `freshness.py`. The load log is the authority for how far each (table, region) is loaded (`max_business_date` of the last successful load); the table is only a cross-check. Status `ok` / `stale` (daily tables more than 2 days behind the extract; receivables expect the last month end whose 9th-of-month load has run) / `unverified` (rows in the table dated after the last successful load). `affects_answer` is true only when the asked period reaches past the verified data, so a Brazil question about Q2 gets no blocker; `cut_to()` gives per-region the date the period label must be cut to. `AccessPolicy.regions()` works out which regions a question can reach, so an India user never sees a Brazil warning. Results match findings: Brazil sales/returns/credits/scans loaded through 21 Sep (9 days behind), 37 non-success loads per table and 149 across Brazil's five tables, and Brazil 31 Aug receivables are the only unverified data in the warehouse (F3). 114 tests pass.
  Assumptions statuses updated in `notes/assumptions.md` (A2 to A10 decided; A5 changed: `sales_packs` metric to be built in step 9; B2 achievement reading confirmed).
- [x] Step 8: `answer.py` (Answer object: status, sentence, results, definitions, period + cut_to, filters + access scope, freshness, warnings/notes/caveats, SQL, request_id; sentence templates read only from result rows), `service.py` (question -> mapper -> validate -> pair owner definitions -> authorize -> compile -> guard -> run -> freshness -> Answer; every ask audited to `backend/var/asks.jsonl`), `main.py` (`POST /ask`, `GET /users`, `/metrics`, `/requests`, `/health`). Show-both: the mapper sets `bare_concept` for an unqualified "sales"; the partner definition is added, or dropped with a caveat if the user's role or the split does not allow it. Currency rule: one row per currency plus a "TOTAL (USD, converted)" row. Freshness warnings are merged to one message per region. 130 tests pass.
  Live check with Gemini (no 429 now): all three requested calls ran through real HTTP. CDO FY26 sales: 6 currency rows + USD 560.3M total, Net sales USD 508.4M, gap 9.3% (H7), one Brazil warning, period cut to 21 Sep for Brazil. India RM asking about Brazil: refused with the reason. BR-S01 TM asking "how did BR-S do": **refused under A7** (the sub-region reaches territories outside their scope); the same TM asking about their own territory gets 134.8% (F6: 135%).
- [x] Step 9 prep (3 commits): D1 to D5, E1, E3 decided; E1 backstop (`mapper/bare.py`: a bare English "sales" forces both definitions, a qualifier forces one, other languages follow the mapper flag); out-of-scope refusals now say what the user can ask ("You can ask about BR-S01."); `GET /requests?reason=`; retired M03 in the catalog as explain-only (`old_bot_sales_sum`, never compiled).
- [x] Step 9a `sales_packs` (proposed, `official: false`, `amounts: false`). Golden check passes: BR-South packs Aug 2025 284,349 and Sep 2025 288,970 against 188,209 and 186,469 a year earlier (findings H3). Field agronomists and loyalty managers can ask for it; asking them for Sales value is refused with "You can ask about Sales (packs) instead." 161 tests pass.
- [x] Step 9b `returns` (proposed, new `reason` dim): packs, credit value in USD at the return-month rate, and return lines, counted by return date. Golden check passes (findings H3): BR-South Feb to Apr 2026 = 181,626 packs, USD 11.82M, 69 / 92 / 86 return lines by month, reasons Unsold stock 104,933 / Overstock 63,981 / Quality 10,685 / Near expiry 2,027 (93.0% unsold or overstock). Exact duplicate return rows removed. 166 tests pass.
