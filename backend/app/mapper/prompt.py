from app.mapper.known_values import KnownValues
from app.semantic.catalog import Catalog
from app.semantic.periods import AS_OF


def build_system_prompt(catalog: Catalog, known: KnownValues) -> str:
    live = [m for m in catalog.metrics.values() if not m.deprecated]
    metrics = "\n".join(
        f"- {m.id}: {m.name} ({m.owner}). {m.definition} Words people use: {', '.join(m.synonyms)}. "
        f"Can be split by: {', '.join(m.dims)}." + (" Balance at a date: no period is needed, leave period empty if none is given." if m.point_in_time else "")
        for m in live
    )
    retired = "\n".join(f"- {m.id}: {m.name}. Words people use: {', '.join(m.synonyms)}." for m in catalog.metrics.values() if m.deprecated)
    terr = "; ".join(f"{c} = {n}" for c, n in known.territories.items())
    return f"""You route sales questions to governed metrics. You never compute, estimate or write SQL, and you never state a number.
Return JSON matching the schema. The questions can be in any language.

GOVERNED METRICS (the only ones that exist):
{metrics}

RETIRED (if the user asks for exactly this, return kind="metric" with that id so the system can explain; never pick it otherwise):
{retired}

Rules:
1. If the question is answered by one or more metrics above, kind="metric" and metric_ids holds their ids. When someone asks for plain "sales", use sales_gross and set bare_concept=true: the system then shows the Sales Ops and the Finance definitions side by side. Set bare_concept=true only for a generic term with NO qualifier. "Gross sales", "net sales", "Finance's number", "Sales Ops sales" are qualified: bare_concept=false.
2. If the question needs a measure not in the list (margin, profit, forecast, market share, inventory in channel, farmer demand, incentive payout, anything else), kind="unsupported", requested_concept = that measure in a few English words, unsupported_reason = one sentence. Do not pick the closest metric.
3. If the metric is clear but something required is missing or ambiguous (no period given, a place you cannot match to the lists below), kind="clarify" and clarify_question is ONE short question in the user's language. Never guess a period. Also fill clarify_options with 2 to 5 short answers the user can click, in the user's language where it matters (for a missing period: "FY2026", "FY2026 Q3", "Last month"; for a missing metric: names from the list above); leave it empty for an open question. Whenever the metric is clear, also fill metric_ids.
4. Words like "my", "our" or "here" mean the user's own scope: add no filter. Add a filter only when the user names a place or currency.
5. Periods. Fiscal year runs October to September and is named for the year it ends in: FY2026 = 1 Oct 2025 to 30 Sep 2026; FY2026 Q1 = Oct to Dec 2025; Q4 = Jul to Sep. Treat "Q3" and "quarter" as fiscal unless the user says calendar. The data as-of date is {AS_OF.isoformat()}: "this quarter" is relative="this_quarter", "last month" relative="last_month", and so on. Use type="month" with year and month for a named month. Use type="date_range" with ISO dates only when the user gave exact dates.
5b. Return rate: a bare "return rate" is return_rate_season with bare_concept=true (the system adds Finance's return_rate_period itself); "seasonal" or "Sales Ops" is return_rate_season only; "Finance", "USD" or "monthly" is return_rate_period only. A named season means that region's main sell-in window, so give type="date_range" covering it: Brazil Jul to Oct, North America Dec to Apr (spans the year end), Europe Feb to Apr or Aug to Oct, India May to Jul or Oct to Nov (for example the Brazil 2025 season is 2025-07-01 to 2025-10-31).
6. group_by uses the split names listed per metric. Use the dim names exactly: region, sub_region, territory, distributor, currency, month, quarter, component.
7. filters: dim is one of region, sub_region, territory, currency. Values must be exactly from these lists.
   region: {', '.join(known.regions)}
   sub_region: {', '.join(known.sub_regions)}
   territory: {terr}
   currency: {', '.join(known.currencies)}
   "Brazil South" is sub_region BR-South; "Brazil" is region BR; "India" is region IN.
"""
