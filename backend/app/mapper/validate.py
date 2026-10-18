"""Turn the mapper's output into queries the compiler accepts, or into a clarification or a decline.
Nothing the LLM says reaches SQL without passing through here."""
import re
from typing import Literal

from pydantic import BaseModel

from app.mapper.known_values import KnownValues
from app.mapper.period_text import explicit_period
from app.mapper.schema import MapperOutput
from app.semantic.catalog import Catalog
from app.semantic.compiler import MetricQuery
from app.semantic.periods import AS_OF, DATA_START, LATEST_LABEL, PeriodError, ResolvedPeriod, resolve

FILTER_DIMS = ("region", "sub_region", "territory", "currency")


# A currency word names the unit the user wants amounts in, not a set of invoices to keep. Only "invoiced in" / "billed in" is a filter.
INVOICED_IN = re.compile(r"\b(invoiced|billed)\s+in\b", re.I)


class Plan(BaseModel):
    queries: list[MetricQuery]
    period: ResolvedPeriod
    bare_concept: bool = False
    notes: list[str] = []  # shown as caveats: things this validation changed about the question


def unsupported_dims(metric, group_by: list[str], filters: dict[str, list[str]]) -> list[str]:
    return [d for d in [*group_by, *filters] if d not in metric.dims]


class Reject(BaseModel):
    status: Literal["clarify", "declined"]
    message: str
    log_reason: str | None = None  # set when the data team should hear about it
    concept: str | None = None
    options: list[str] = []  # clarify: choices the user can click


PERIOD_OPTIONS = ["FY2026", "FY2026 Q3", "Last month"]
MAX_OPTIONS, MAX_OPTION_LEN = 6, 40


def clean_options(options: list[str]) -> list[str]:
    """The model's suggested answers are only text the user may click and the system re-asks: keep them short and few."""
    seen: list[str] = []
    for o in options:
        o = " ".join(o.split())
        if o and len(o) <= MAX_OPTION_LEN and o not in seen:
            seen.append(o)
    return seen[:MAX_OPTIONS]


def validate(out: MapperOutput, catalog: Catalog, known: KnownValues, question: str | None = None) -> Plan | Reject:
    if out.kind == "clarify":
        options = clean_options(out.clarify_options)
        ids = [i for i in out.metric_ids if i in catalog.metrics and not catalog.metrics[i].deprecated]
        # the metric is known and no period was given anywhere: the missing piece is the period, so offer the standard choices
        if not options and ids and out.period is None and not all(catalog.metrics[i].point_in_time for i in ids) \
                and not (question and explicit_period(question)):
            options = PERIOD_OPTIONS
        return Reject(status="clarify", message=out.clarify_question or "Could you say a bit more about what you want to know?", options=options)
    if out.kind == "unsupported":
        concept = out.requested_concept or "this measure"
        return Reject(status="declined", log_reason="undefined_metric", concept=concept,
                      message=f"I don't have a governed definition for {concept}, so I won't guess a number.")

    ids = list(dict.fromkeys(out.metric_ids))
    unknown = [i for i in ids if i not in catalog.metrics]
    if not ids or unknown:
        concept = out.requested_concept or ", ".join(unknown) or "this measure"
        return Reject(status="declined", log_reason="undefined_metric", concept=concept,
                      message=f"I don't have a governed definition for {concept}, so I won't guess a number.")

    retired = next((catalog.metrics[i] for i in ids if catalog.metrics[i].deprecated), None)
    if retired:  # explain, never answer
        return Reject(status="declined", message=retired.deprecated_note or f"{retired.name} is retired.", concept=retired.name)

    spec = out.period or (explicit_period(question) if question else None)  # fills a gap the model left; never overrides it
    if spec is None and all(catalog.metrics[i].point_in_time for i in ids):
        period = ResolvedPeriod(start=DATA_START, end=AS_OF, label=LATEST_LABEL)  # a balance: the latest snapshot
    elif spec is None:
        return Reject(status="clarify", message="Which period do you mean (for example FY2026 Q1, or last month)?",
                      options=PERIOD_OPTIONS)
    else:
        period = None
    try:
        period = period or resolve(spec)
    except PeriodError as e:
        if e.code == "period_unavailable":
            return Reject(status="declined", log_reason="period_unavailable", concept=e.message, message=e.message)
        return Reject(status="clarify", message=e.message, options=PERIOD_OPTIONS)

    stuck = next((catalog.metrics[i] for i in ids if catalog.metrics[i].current_only and period.end < AS_OF), None)
    if stuck:
        return Reject(status="clarify", message=f"{stuck.name} is only known as at today's data ({AS_OF.day} {AS_OF.strftime('%b %Y')}): "
                                                "what was pending in an earlier period is not in the data. Do you want the current position?",
                      options=["Current position"])

    filters: dict[str, list[str]] = {}
    for f in out.filters:
        if f.dim not in FILTER_DIMS:
            return Reject(status="clarify", message=f"I can filter by {', '.join(FILTER_DIMS)}, not by {f.dim}.")
        valid = {v.lower(): v for v in known.valid(f.dim)}
        values = []
        for raw in f.values:
            hit = valid.get(raw.strip().lower())
            if hit is None:
                return Reject(status="clarify",
                              message=f"I don't recognise {raw!r} as a {f.dim.replace('_', ' ')}. Options: {', '.join(sorted(valid.values()))}.",
                              options=sorted(valid.values()))
            values.append(hit)
        filters.setdefault(f.dim, []).extend(values)

    notes: list[str] = []
    if "currency" in filters and not (question and INVOICED_IN.search(question)):
        shown = [c for c in filters.pop("currency") if c != "USD"]  # USD is always shown: every currency split carries a USD total
        if shown:
            notes.append(f"Amounts are shown in each currency's own units and in USD; I can't show them in {', '.join(shown)}. "
                         f"Say \"invoiced in {shown[0]}\" to keep only what was invoiced in that currency.")

    for mid in ids:
        m = catalog.metrics[mid]
        bad = unsupported_dims(m, out.group_by, filters)
        if bad:
            concept = f"{m.name} by {', '.join(bad)}"
            return Reject(status="declined", log_reason="undefined_metric", concept=concept,
                          message=f"{m.name} is not defined by {', '.join(bad)}, so I can't answer that. I've noted it for the data team.")

    return Plan(
        queries=[MetricQuery(metric_id=i, start=period.start, end=period.end, group_by=out.group_by, filters=filters) for i in ids],
        period=period,
        bare_concept=out.bare_concept,
        notes=notes,
    )
