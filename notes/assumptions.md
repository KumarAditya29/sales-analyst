# Assumptions and decisions to confirm

Status: **Decided** = Kumar decided it. **To confirm** = I assumed it to keep building; change it if wrong.
Every item says where it is enforced, so a change is a small edit.

## A. Access control (step 6)

| # | Assumption | Why | Where | Status |
|---|---|---|---|---|
| A1 | **TM sell-through.** A Territory Manager gets own territory, own prior year, and a peer **ratio only**, aggregated over at least 3 peer territories, never peer volumes. With fewer than 3 peers, no peer ratio is shown. | The matrix gives TMs "Own territory" only, so peers must not leak. A ratio over 3+ territories hides any one territory's volume. NA and EU have 8 territories each; BR has 4+4; IN has 4+6, so peers exist everywhere. | To build in step 9 (`sell_through_ratio`). `domain_access().territories` already tells the metric which territories the user may see. | **Decided** (Kumar, 17 Oct 2026). Confirm the threshold of 3 when the metric is built. |
| A2 | A **specific (role, domain) row overrides the `*` row**; no row means no access. | Doc 07: "A role with no row for a data domain has no access to it. `*` means all domains unless a more specific row says otherwise." CDO: `*` Global but receivables None. | `AccessPolicy._row` | Per doc 07 |
| A3 | **BI Analyst is refused every business question.** | Matrix note: "Service access for maintenance. Not for business questions." The row says Global, so I read the note as a block, not a grant. | `business_questions_allowed`, parsed from the note text | To confirm |
| A4 | **CDO "aggregates only" = no distributor grain** (grouping or filtering by distributor is refused). Territory, region and period splits are allowed. | Matrix note: "Aggregates only in BI. No distributor-level credit data." Doc 07: "Global aggregates". | `DomainAccess.aggregates_only` | To confirm |
| A5 | **"Quantities only" roles (Field Agronomist, Loyalty Program Manager on sell-in) are refused any metric flagged `amounts: true`**, instead of getting the number with the amount stripped. | A metric either is an amount or is not. Nothing in v1 is a pack-based metric over sell-in alone, so these roles get packs only once a quantity metric exists (sell-through, returns in packs). | `metrics.yaml: amounts`, `authorize` | To confirm |
| A6 | **Loyalty Program Manager sees credits with `scheme_type = 'Loyalty'` only.** | Matrix note "Loyalty schemes only". The data has one loyalty type, `Loyalty` (e.g. "Loyalty scan bonus FY2026"). | predicate on `schemes_credits` | To confirm |
| A7 | **A question that reaches outside the user's scope is refused with a reason, not silently narrowed.** A TM asking for BR-South, or an RM asking for "Brazil", is told what they can see. | A narrowed answer reads as the whole answer. A sub-region or region total would also disclose other territories' numbers. | `_implied_territories`, `authorize` | To confirm |
| A8 | **A user with no value for the attribute their scope needs gets no rows** (predicate `false`), never a wider scope. The answer layer must say "no data in your scope" rather than show a zero. | Fail closed. Today every user has the attributes their role needs (tested). | `domain_access` | Decided in the plan |
| A9 | **KAM filters only narrow.** A KAM filtering by region or territory still sees only assigned distributors. | KAM scope is by distributor, not by place, so there is no place to deny against. | `authorize` skips the territory check when `territories is None` | To confirm |
| A10 | The matrix `notes` column is **parsed for four phrases** ("quantities only", "aggregates only", "loyalty schemes only", "not for business questions"). | The CSV is the source of truth, so the rules are not copied into code. A test pins the result per role, so a CSV edit that breaks parsing fails loudly. | `_flags`, `test_access.py` | To confirm |
| A11 | **Weather is a matrix domain with no metric yet.** Resolved and tested, not used in v1. | Nothing in the chosen scope needs weather. | | Deferred |

## B. Decisions already made (from the planning session, for the record)

| # | Decision | Status |
|---|---|---|
| B1 | Plain "sales", "return rate" or "active distributor" shows **both owner definitions side by side**, labelled, with the gap. | Decided |
| B2 | Sales across currencies shows **one local row per currency plus a USD total** labelled "converted for comparison, not M01". Target achievement is never summed across currencies: the pack defines no rate for targets. | Decided (the achievement part is my reading of M04, to confirm) |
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
