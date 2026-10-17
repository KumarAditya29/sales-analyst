"""Data freshness from table_load_log, cross-checked against the tables themselves.

The load log is the authority for how far a region's data is loaded (`max_business_date` of the last
successful load). The table is only a cross-check: rows dated after that point have no successful load behind
them, so they are `unverified` (this is the Brazil 31 Aug receivables case, findings F3).
"""
from datetime import date, datetime, timedelta
from typing import Literal

import duckdb
from pydantic import BaseModel

from app.config import EXTRACT_DATE
from app.semantic.catalog import Catalog

EXTRACT = date.fromisoformat(EXTRACT_DATE)
DAILY_TOLERANCE_DAYS = 2  # a daily table more than this far behind the extract date is stale
RECEIVABLES_LOAD_DAY = 9  # the log shows the monthly receivables load on the 9th (Jul 9, Aug 9, Sep 9)
REGION_NAMES = {"NA": "North America", "BR": "Brazil", "EU": "Europe", "IN": "India"}
TABLE_TEXT = {
    "sell_in_orders": "sales", "returns": "returns", "schemes_and_credits": "scheme credits",
    "dealer_scans": "dealer scans", "receivables_aging": "receivables", "fx_rates": "exchange rates",
    "weather_weekly": "weather",
}
# Latest business date present in the table per region, for the cross-check against the log.
TABLE_MAX_SQL = {
    "sell_in_orders": "select d.region_code, max(invoice_date) from sell_in_orders s join distributors d using (distributor_id) group by 1",
    "returns": "select d.region_code, max(return_date) from returns s join distributors d using (distributor_id) group by 1",
    "schemes_and_credits": "select d.region_code, max(issue_date) from schemes_and_credits s join distributors d using (distributor_id) group by 1",
    "dealer_scans": "select t.region_code, max(week_start) from dealer_scans s join dealers x using (dealer_id) join territories t on t.territory_code = x.territory_code group by 1",
    "receivables_aging": "select d.region_code, max(snapshot_date) from receivables_aging s join distributors d using (distributor_id) group by 1",
}


class Freshness(BaseModel):
    table: str
    region: str
    data_through: date | None
    last_success_at: datetime | None
    expected_through: date
    days_behind: int | None
    non_success_loads: int
    non_success_since_last_success: int
    latest_failure: date | None
    latest_failure_reason: str | None
    rows_after_verified: date | None  # latest date in the table beyond data_through, if any
    status: Literal["ok", "stale", "unverified"]
    affects_answer: bool  # the asked period reaches past the verified data
    warning: str | None


def _fmt(d: date) -> str:
    return f"{d.day} {d.strftime('%b %Y')}"


def expected_through(table: str, extract: date = EXTRACT) -> date:
    if table == "receivables_aging":  # last month end whose monthly load has already run
        m = extract.replace(day=1)
        while True:
            month_end = m - timedelta(days=1)
            if month_end + timedelta(days=RECEIVABLES_LOAD_DAY) <= extract:
                return month_end
            m = month_end.replace(day=1)
    return extract - timedelta(days=DAILY_TOLERANCE_DAYS)


def tables_for(catalog: Catalog, metric_ids: list[str]) -> list[str]:
    """Load-tracked tables a set of metrics reads, from the CTEs they use."""
    names = {t for mid in metric_ids for c in catalog.closure(catalog.metrics[mid].ctes) for t in c.tables}
    return sorted(names & set(TABLE_TEXT))


def _warning(table: str, region: str, status: str, e: dict) -> str | None:
    if status == "ok":
        return None
    what, where = TABLE_TEXT[table], REGION_NAMES.get(region, region)
    through = _fmt(e["data_through"]) if e["data_through"] else "no successful load"
    if status == "unverified":
        return (f"{where} {what} for {_fmt(e['rows_after_verified'])} are in the warehouse, but the load log shows no successful "
                f"{where} {what} load after {through}"
                + (f" (the {_fmt(e['latest_failure'])} load: {e['reason']})" if e["non_success"] else "")
                + ". Treat them as unverified until the BI team confirms their source.")
    text = f"{where} {what} are loaded through {through}, {e['days_behind']} days behind the {_fmt(EXTRACT)} extract."
    if e["non_success"]:
        text += (f" {e['non_success']} loads failed or were skipped since 1 Jul 2026"
                 f" (latest {_fmt(e['latest_failure'])}: {e['reason'].split(': ', 1)[-1]}).")
    return text


def freshness_for(con: duckdb.DuckDBPyConnection, tables: list[str], regions: set[str], period_end: date) -> list[Freshness]:
    """One entry per (table, region) the answer depends on. Global feeds (fx, weather) are reported under GLOBAL."""
    out = []
    table_max = {t: dict(con.execute(TABLE_MAX_SQL[t]).fetchall()) for t in tables if t in TABLE_MAX_SQL}
    for table in tables:
        for region in sorted(regions) if table in TABLE_MAX_SQL else ["GLOBAL"]:
            last_ok_at, through, last_ok_started = con.execute(
                """select max(load_completed_at) filter (status = 'Success'), max(max_business_date) filter (status = 'Success'),
                          max(load_started_at) filter (status = 'Success')
                   from table_load_log where table_name = ? and region = ?""", [table, region]).fetchone()
            n_bad, last_bad, reason = con.execute(
                """select count(*) filter (status <> 'Success'), max(load_started_at::date) filter (status <> 'Success'),
                          arg_max(status, load_started_at) filter (status <> 'Success')
                   from table_load_log where table_name = ? and region = ?""", [table, region]).fetchone()
            since = con.execute(
                "select count(*) from table_load_log where table_name = ? and region = ? and status <> 'Success' and load_started_at > ?",
                [table, region, last_ok_started or datetime.min]).fetchone()[0]
            exp = expected_through(table)
            beyond = table_max.get(table, {}).get(region)
            beyond = beyond if beyond and (through is None or beyond > through) else None
            if beyond:
                status = "unverified"
            elif through is None or through < exp:
                status = "stale"
            else:
                status = "ok"
            e = {"data_through": through, "days_behind": (EXTRACT - through).days if through else None,
                 "non_success": n_bad, "latest_failure": last_bad, "reason": reason or "", "rows_after_verified": beyond}
            out.append(Freshness(
                table=table, region=region, data_through=through, last_success_at=last_ok_at, expected_through=exp,
                days_behind=e["days_behind"], non_success_loads=n_bad, non_success_since_last_success=since,
                latest_failure=last_bad, latest_failure_reason=reason, rows_after_verified=beyond, status=status,
                affects_answer=status != "ok" and (through is None or period_end > through),
                warning=_warning(table, region, status, e),
            ))
    return out


def _join(words: list[str]) -> str:
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + " and " + words[-1]


def summarize(entries: list[Freshness]) -> list[str]:
    """One message per region and cause instead of one per table: stale tables with the same history are merged
    ("Brazil sales, returns and scheme credits are loaded through ..."). Unverified entries keep their own message."""
    order = list(TABLE_TEXT)
    out: list[str] = []
    groups: dict[tuple, list[Freshness]] = {}
    for e in sorted(entries, key=lambda e: (e.region, order.index(e.table))):
        if e.status == "stale":
            groups.setdefault((e.region, e.data_through, e.non_success_loads, e.latest_failure, e.latest_failure_reason), []).append(e)
        elif e.warning:
            out.append(e.warning)
    for (region, through, n_bad, last_bad, reason), grp in groups.items():
        where = REGION_NAMES.get(region, region)
        what = _join([TABLE_TEXT[e.table] for e in grp])
        text = f"{where} {what} {'are' if len(grp) > 1 else 'is'} loaded through {_fmt(through)}, {grp[0].days_behind} days behind the {_fmt(EXTRACT)} extract."
        if n_bad:
            text += f" {n_bad} loads failed or were skipped since 1 Jul 2026 (latest {_fmt(last_bad)}: {reason.split(': ', 1)[-1]})."
        out.append(text)
    return out


def cut_to(entries: list[Freshness]) -> dict[str, date]:
    """Per region, the date the answer's period must be cut to: where verified data ends, if the period reaches past it."""
    cut: dict[str, date] = {}
    for e in entries:
        if e.affects_answer and e.status == "stale" and e.data_through and e.region != "GLOBAL":  # unverified rows are shown, with a warning
            cut[e.region] = min(cut.get(e.region, e.data_through), e.data_through)
    return cut
