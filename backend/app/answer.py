"""The Answer object and the sentence templates. Every number in a sentence is read from SQL result rows;
nothing here computes a business figure except the arithmetic gap between two returned totals."""
from datetime import date
from typing import Any, Literal

from pydantic import BaseModel

from app.freshness import REGION_NAMES, Freshness
from app.semantic.periods import AS_OF, LATEST_LABEL

Status = Literal["answered", "clarify", "declined", "denied", "error"]


class Column(BaseModel):
    name: str
    label: str
    kind: Literal["dim", "measure"]
    unit: str | None = None  # local | usd | pct
    converted_for_comparison: bool = False


class Result(BaseModel):
    metric_id: str
    name: str
    columns: list[Column]
    rows: list[dict[str, Any]]
    truncated: bool = False
    sentence: str = ""  # this metric's own sentence, so a paired answer can show each owner's figure with its words


class Definition(BaseModel):
    id: str
    name: str
    owner: str
    source_id: str | None
    official: bool
    definition: str
    formula: str
    date_basis: str
    currency_rule: str


class PeriodInfo(BaseModel):
    label: str
    start: date
    end: date
    cut_to: dict[str, date] = {}  # region -> date its verified data ends, when that is before the period end


class FiltersInfo(BaseModel):
    group_by: list[str] = []
    filters: dict[str, list[str]] = {}
    scope: list[str] = []  # what the user's role limited the answer to, e.g. "your territory (BR-S01)"


class SqlItem(BaseModel):
    metric_id: str
    sql: str


class Answer(BaseModel):
    status: Status
    question: str
    user_id: str
    role: str
    sentence: str
    results: list[Result] = []
    definitions: list[Definition] = []
    period: PeriodInfo | None = None
    filters: FiltersInfo | None = None
    freshness: list[Freshness] = []
    warnings: list[str] = []  # freshness problems that affect this answer
    notes: list[str] = []  # freshness facts that do not
    caveats: list[str] = []
    sql: list[SqlItem] = []
    request_id: str | None = None  # set when the question was logged for the data team
    pair_note: str | None = None  # paired answers: why the two definitions differ, and the gap between them
    options: list[str] = []  # clarify: choices the user can click to answer the question
    can_ask: list[str] = []  # denied: what the user can ask about instead


def fmt_date(d: date) -> str:
    return f"{d.day} {d.strftime('%b %Y')}"


def money(v: float, ccy: str) -> str:
    a = abs(v)
    if a >= 1e9:
        return f"{ccy} {v / 1e9:.2f}B"
    if a >= 1e6:
        return f"{ccy} {v / 1e6:.1f}M"
    if a >= 1e3:
        return f"{ccy} {v / 1e3:.1f}K"
    return f"{ccy} {v:,.0f}"


def cut_text(cut_to: dict[str, date]) -> str:
    if not cut_to:
        return ""
    parts = [f"{REGION_NAMES.get(r, r)} data runs only to {fmt_date(d)}" for r, d in sorted(cut_to.items())]
    return " " + "; ".join(parts) + "."


def _for(period_label: str) -> str:
    """" for FY2026", or ", latest data" for a balance asked without dates ("for latest available" reads as a mistake)."""
    return ", latest data" if period_label == LATEST_LABEL else f" for {period_label}"


def drop_repeats(items: list[str]) -> list[str]:
    """A caveat that only repeats the opening of a longer one adds nothing ("A balance at a month end, not a flow." said by
    three metrics that each add their own tail), so keep the longer."""
    unique = list(dict.fromkeys(items))
    return [c for c in unique if not any(o != c and o.startswith(c) for o in unique)]


def _split(rows: list[dict], dims: list[str]):
    """Data rows only, and whether the result is a single group (no dimension other than currency)."""
    data = [r for r in rows if r.get("row_type", "data") == "data"]
    return data, all(d == "currency" for d in dims)


def _sell_through_by_month(data: list[dict], period_label: str) -> str:
    """Month rows, one sentence: how many months, and the month furthest below its year-earlier ratio (found in code, from the rows)."""
    s = f"Sell-through for {period_label}, by month: {len(data)} months (see the table and chart)."
    worst = min((r for r in data if r["change_vs_prior_year_pct"] is not None), key=lambda r: r["change_vs_prior_year_pct"], default=None)
    if worst is None:
        return s
    below = sum(1 for r in data if (r["change_vs_prior_year_pct"] or 0) < 0)
    s += (f" {below} of {len(data)} months are below the same month a year earlier. The largest fall is {worst['month'].strftime('%b %Y')}: "
          f"{worst['ratio']:.2f} scans per pack against {worst['ratio_prior_year']:.2f} ({worst['change_vs_prior_year_pct']:+.0f}%)")
    if worst["peer_ratio"] is not None:
        s += f", while peer territories went from {worst['peer_ratio_prior_year']:.2f} to {worst['peer_ratio']:.2f} ({worst['peer_change_pct']:+.0f}%)"
    return s + "."


def metric_sentence(metric_id: str, name: str, rows: list[dict], dims: list[str], period_label: str) -> str:
    data, single = _split(rows, dims)
    if not data and metric_id not in ("overdue", "receivables_outstanding", "disputed", "return_rate_season"):
        return f"{name}{_for(period_label)}: no data in your scope" + ("." if period_label == LATEST_LABEL else " for this period.")
    if metric_id == "sell_through_ratio":
        if dims == ["month"]:
            return _sell_through_by_month(data, period_label)
        if not single:
            shown = [d for d in dims if d != "currency"]
            return f"Sell-through for {period_label}, split by {', '.join(shown)}: {len(data)} rows (see the table)."
        r = data[0]
        if r["ratio"] is None:
            return f"Sell-through for {period_label}: no sell-in in this period, so there is no ratio."
        s = f"Sell-through for {period_label}: {r['ratio']:.2f} scans per pack sold in ({r['scans']:,.0f} scans on {r['sellin_packs']:,.0f} packs)."
        if r["ratio_prior_year"] is not None:
            s += f" Same dates a year earlier: {r['ratio_prior_year']:.2f} ({r['change_vs_prior_year_pct']:+.0f}%)."
        if r["peer_ratio"] is not None:
            s += f" Peer territories ({r['peer_territories']:.0f}): {r['peer_ratio']:.2f}, was {r['peer_ratio_prior_year']:.2f} ({r['peer_change_pct']:+.0f}%)."
        else:
            s += " No peer comparison for this selection."
        if r["sub_region_rank"] is not None:
            s += (f" Among the {r['sub_regions_ranked']:.0f} sub-regions in your scope that have peers it ranks {r['sub_region_rank']:.0f} of "
                  f"{r['sub_regions_ranked']:.0f} on combined gap (1 = furthest behind)")
            s += f", {r['lead_over_next_pts']:.0f} points worse than the next." if r["lead_over_next_pts"] is not None else "."
        return s
    if metric_id == "return_rate_season":
        outside = sum(r["outside_season_packs"] or 0 for r in data)
        tail = (f" {outside:,.0f} packs ordered in this period fall outside every season (the region's main sell-in windows) and are not counted."
                if outside else "")
        in_season = [r for r in data if r.get("ordered_packs")]
        if not in_season:
            return f"Return rate (Sales Ops, by season) for {period_label}: no orders in this period fall inside a season.{tail}"
        if not single:
            shown = [d for d in dims if d != "currency"]
            return f"Return rate (Sales Ops, by season) for {period_label}, split by {', '.join(shown)}: {len(in_season)} rows (see the table).{tail}"
        o, rt = sum(r["ordered_packs"] for r in in_season), sum(r["returned_packs"] for r in in_season)
        return (f"Return rate (Sales Ops, by season) for {period_label}: {100 * rt / o:.2f}% "
                f"({rt:,.0f} packs returned of {o:,.0f} ordered in a season).{tail}")
    if not single:
        shown = [d for d in dims if d != "currency"]
        return f"{name}{_for(period_label)}, split by {', '.join(shown)}: {len(data)} rows (see the table)."
    if metric_id == "sales_gross":
        local = "; ".join(money(r["sales_local"], r["currency"]) for r in data)
        s = f"Sales (gross, Sales Ops) for {period_label}: {local}."
        if len(data) > 1:
            total = sum(r["sales_usd"] for r in data)
            s += f" About {money(total, 'USD')} in total if converted to USD, for comparison only (not the official definition)."
        return s
    if metric_id == "credit_issue_days":
        r = data[0]
        if not r["credits_issued"]:
            return f"Credit note issue time for {period_label}: no credit notes were issued for accruals in this period."
        return (f"Credit notes accrued in {period_label} and since issued: {r['credits_issued']:,.0f}. Median {r['median_days']:.0f} days from accrual to issue "
                f"(90% within {r['p90_days']:.0f}); {r['pct_within_30_days']:.1f}% within the 30-day policy; "
                f"{r['pct_over_120_days']:.1f}% took more than 120 days; the longest {r['longest_days']:.0f}.")
    if metric_id == "credits_pending":
        n = sum(r["pending_credits"] for r in data)
        if not n:
            return f"No credit notes are pending in your scope as at {fmt_date(AS_OF)}."
        local = "; ".join(money(r["pending_local"], r["currency"]) for r in data)
        s = f"Pending credit notes at {fmt_date(AS_OF)}: {n:,.0f} credit{'s' if n != 1 else ''} ({local})"
        if len(data) > 1:
            s += f", about {money(sum(r['pending_usd'] for r in data), 'USD')} converted for comparison"
        past = sum(r["past_policy_credits"] for r in data)
        return s + f". {past:,.0f} {'are' if past != 1 else 'is'} past the 30-day issue policy; the oldest has waited {max(r['oldest_age_days'] for r in data):,.0f} days."
    if metric_id in ("overdue", "receivables_outstanding", "disputed"):
        if not data or data[0]["as_at"] is None:
            return f"{name} for {period_label}: no month-end snapshot falls inside this period."
        at = fmt_date(data[0]["as_at"])
        if metric_id == "receivables_outstanding":
            return f"Receivables outstanding at {at}: {money(data[0]['outstanding_usd'], 'USD')}, of which {money(data[0]['not_due_usd'], 'USD')} is not yet due."
        if metric_id == "overdue":
            return (f"Overdue receivables at {at}: {money(data[0]['overdue_usd'], 'USD')}, of which "
                    f"{money(data[0]['overdue_90_plus_usd'], 'USD')} is 90+ days past due (critical).")
        n = data[0]["disputing_distributors"]
        return f"Disputed receivables at {at}: {money(data[0]['disputed_usd'], 'USD')} withheld by {n:,.0f} distributor{'s' if n != 1 else ''}."
    if metric_id == "return_rate_period":
        r = data[0] if len(data) == 1 else None
        tot_r, tot_s = sum(x["returned_usd"] for x in data), sum(x["sales_usd"] for x in data)
        rate = f"{100 * tot_r / tot_s:.2f}%" if tot_s else "n/a"
        return f"Return rate (Finance) for {period_label}: {rate} (returns {money(tot_r, 'USD')} credited against Sales {money(tot_s, 'USD')})."
    if metric_id == "returns":
        packs, usd, n = (sum(r[k] for r in data) for k in ("returned_packs", "returned_usd", "return_lines"))
        return f"Returns for {period_label}: {packs:,.0f} packs, {money(usd, 'USD')} credited ({n:,.0f} return lines)."
    if metric_id == "sales_packs":
        return f"Sales (packs) for {period_label}: {sum(r['packs'] for r in data):,.0f} packs."
    if metric_id == "net_sales":
        return f"Net sales (Finance) for {period_label}: {money(sum(r['net_sales_usd'] for r in data), 'USD')}."
    if metric_id == "achievement_net_of_later_returns":
        parts = []
        for r in data:
            if r["achievement_pct"] is None:
                parts.append(f"no target set ({r['currency']})")
            else:
                parts.append(f"{r['achievement_net_pct']:.1f}% net of later returns, against {r['achievement_pct']:.1f}% on gross Sales "
                             f"(sales {money(r['sales_local'], r['currency'])}, later returns {money(r['later_returns_local'], r['currency'])}, "
                             f"target {money(r['target_local'], r['currency'])})")
        return f"Target achievement for {period_label}: " + "; ".join(parts) + "."
    if metric_id == "target_achievement":
        parts = []
        for r in data:
            if r["achievement_pct"] is None:
                parts.append(f"no target set ({r['currency']})")
            else:
                parts.append(f"{r['achievement_pct']:.1f}% (sales {money(r['sales_local'], r['currency'])} "
                             f"against target {money(r['target_local'], r['currency'])})")
        return f"Target achievement for {period_label}: " + "; ".join(parts) + "."
    return f"{name}{_for(period_label)}: {len(data)} rows."


def gap_sentence(sales_rows: list[dict], net_rows: list[dict]) -> str | None:
    """Sales (converted to USD) against Net sales, when both are plain totals. Two returned numbers, one subtraction."""
    s = [r for r in sales_rows if r.get("row_type", "data") == "data"]
    n = [r for r in net_rows if r.get("row_type", "data") == "data"]
    if not s or not n:
        return None
    sales_usd, net_usd = sum(r["sales_usd"] for r in s), sum(r["net_sales_usd"] for r in n)
    if not sales_usd:
        return None
    diff = sales_usd - net_usd
    word = "below" if diff >= 0 else "above"
    return (f"Net sales is {money(abs(diff), 'USD')} {word} Sales ({abs(diff) / sales_usd * 100:.1f}%), comparing Sales converted to USD "
            f"with Net sales. The two answer different questions: Sales ignores later returns and credit notes, Net sales deducts them.")


class Section(BaseModel):
    title: str
    available: bool
    reason: str | None = None  # why it is not shown to this user
    results: list[Result] = []
    definitions: list[Definition] = []
    caveats: list[str] = []
    sql: list[SqlItem] = []


class NotAvailable(BaseModel):
    item: str
    reason: str


class DistributorView(BaseModel):
    distributor: dict[str, Any]
    sections: dict[str, Section]
    not_available: list[NotAvailable]
    scope: list[str] = []
    freshness: list[Freshness] = []
    warnings: list[str] = []
    notes: list[str] = []
