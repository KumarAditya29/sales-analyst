import re
from datetime import date, timedelta

from pydantic import BaseModel

from app.config import ROW_LIMIT
from app.semantic.catalog import DIM_EXPRS, Catalog

SAFE_VALUE = re.compile(r"^[A-Za-z0-9 _.\-]{1,40}$")
QUARTER_START_MONTHS = (1, 4, 7, 10)


class CompileError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


class MetricQuery(BaseModel):
    metric_id: str
    start: date
    end: date
    group_by: list[str] = []
    filters: dict[str, list[str]] = {}


class Compiled(BaseModel):
    metric_id: str
    sql: str
    dims: list[str]
    measures: list[dict]
    domains: list[str]


def _is_quarter_start(d: date) -> bool:
    return d.day == 1 and d.month in QUARTER_START_MONTHS


def quarter_aligned(start: date, end: date) -> bool:
    return end >= start and _is_quarter_start(start) and _is_quarter_start(end + timedelta(days=1))


def minus_one_year(d: date) -> date:
    try:
        return d.replace(year=d.year - 1)
    except ValueError:  # 29 Feb
        return d.replace(year=d.year - 1, day=28)


def windows_sql(start: date, end: date, by_month: bool) -> str:
    """The `win` relation for a windowed metric: m (the label date), the window, and the same dates a year earlier.
    One window for the asked dates, or one per calendar month (the first and last clipped to the asked dates)."""
    spans = []
    if by_month:
        first = start.replace(day=1)
        while first <= end:
            nxt = (first.replace(day=28) + timedelta(days=4)).replace(day=1)
            spans.append((first, max(first, start), min(nxt - timedelta(days=1), end)))
            first = nxt
    else:
        spans.append((start, start, end))
    rows = ", ".join(
        f"(date '{m}', date '{ws}', date '{we}', date '{minus_one_year(ws)}', date '{minus_one_year(we)}')" for m, ws, we in spans)
    return f"select * from (values {rows}) t(m, ws, we, pys, pye)"


UNSCOPED_REF = re.compile(r"\b\w+_all\b")


def sql_literal(value: str) -> str:
    if not SAFE_VALUE.match(value):
        raise CompileError("bad_filter_value", f"Filter value {value!r} is not allowed.")
    return "'" + value.replace("'", "''") + "'"


def compile_query(q: MetricQuery, catalog: Catalog, scope: dict[str, str]) -> Compiled:
    """Compile a governed metric query to SQL. `scope` maps each scope domain the metric reads to a
    predicate over the boundary CTE columns. A missing domain fails closed."""
    metric = catalog.metrics.get(q.metric_id)
    if metric is None:
        raise CompileError("unknown_metric", f"No governed metric {q.metric_id!r}.")
    if metric.deprecated:
        raise CompileError("deprecated_metric", metric.deprecated_note or f"{metric.name} is retired.")
    if q.end < q.start:
        raise CompileError("bad_period", "The period ends before it starts.")
    if metric.requires_quarter_aligned and not quarter_aligned(q.start, q.end):
        raise CompileError(
            "period_not_quarter_aligned",
            f"{metric.name} compares against quarterly targets, so the period must be whole fiscal quarters.",
        )

    if metric.max_period_days and (q.end - q.start).days + 1 > metric.max_period_days:
        raise CompileError("period_too_long", f"{metric.name} compares with the same dates a year earlier, so the period can be at most "
                           f"{metric.max_period_days} days.")
    if UNSCOPED_REF.search(metric.fact_sql) and not metric.unscoped_peer_aggregates:
        raise CompileError("unscoped_read", f"{metric.name} reads unscoped data without being marked as a peer aggregate.")

    dims = list(dict.fromkeys([*metric.always_group_by, *q.group_by]))
    for d in [*dims, *q.filters]:
        if d not in metric.dims:
            raise CompileError("dim_not_allowed", f"{metric.name} cannot be split or filtered by {d!r}.")

    domains = sorted(catalog.domains(q.metric_id))
    missing = [d for d in domains if d not in scope]
    if missing:
        raise CompileError("no_scope", f"No access scope supplied for {', '.join(missing)}.")

    fact = (metric.fact_sql.strip().replace("{start}", q.start.isoformat()).replace("{end}", q.end.isoformat())
            .replace("{py_start}", minus_one_year(q.start).isoformat()).replace("{py_end}", minus_one_year(q.end).isoformat()))
    if metric.windowed:
        fact = fact.replace("{windows}", windows_sql(q.start, q.end, "month" in dims))
    where = [
        f"{DIM_EXPRS[d]} in ({', '.join(sql_literal(v) for v in values)})"
        for d, values in q.filters.items()
        if values
    ]
    select_dims = [f"{DIM_EXPRS[d]} as {d}" for d in dims]
    select_measures = [f"{m.expr} as {m.name}" for m in metric.measures]
    parts = [
        catalog.with_clause(metric.ctes, scope, strict=True) + ",",
        f"fact as (\n{fact}\n)",
        "select " + ", ".join([*select_dims, *select_measures]),
        "from fact",
    ]
    if where:
        parts.append("where " + " and ".join(where))
    if dims:
        parts.append("group by " + ", ".join(str(i + 1) for i in range(len(dims))))
        parts.append("order by " + ", ".join(str(i + 1) for i in range(len(dims))))
    parts.append(f"limit {ROW_LIMIT}")
    return Compiled(
        metric_id=q.metric_id,
        sql="\n".join(parts),
        dims=dims,
        measures=[m.model_dump() for m in metric.measures],
        domains=domains,
    )
