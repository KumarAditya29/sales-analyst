from pathlib import Path

import yaml
from pydantic import BaseModel, model_validator

SEMANTIC_DIR = Path(__file__).parent
SCOPE_DOMAINS = {"sell_in", "returns", "targets", "dealer_scans", "receivables", "schemes_credits"}
BOUNDARY_COLUMNS = ("region", "sub_region", "terr", "distributor_id")


class Cte(BaseModel):
    name: str
    sql: str
    rule: str
    tables: list[str] = []
    depends_on: list[str] = []
    scoped: str | None = None


DIM_EXPRS = {
    "region": "region",
    "sub_region": "sub_region",
    "territory": "terr",
    "distributor": "distributor_id",
    "currency": "currency",
    "component": "component",
    "reason": "reason",
    "credit": "credit_id",
    "scheme": "scheme",
    "scheme_type": "scheme_type",
    "season": "season",
    "month": "date_trunc('month', d)::date",
    "quarter": "date_trunc('quarter', d)::date",
}


class Measure(BaseModel):
    name: str
    expr: str
    unit: str  # local | usd | pct | packs | count | ratio
    converted_for_comparison: bool = False


class Metric(BaseModel):
    id: str
    name: str
    owner: str
    source_id: str | None = None
    official: bool = True
    deprecated: bool = False
    deprecated_note: str | None = None
    definition: str
    formula: str
    date_basis: str
    currency_rule: str
    pair_with: str | None = None
    bare_terms: list[str] = []  # unqualified words that should show both owners' definitions (English; deterministic backstop)
    qualifiers: list[str] = []  # words that pick one definition ("gross", "net", "Finance")
    synonyms: list[str] = []
    ctes: list[str] = []
    amounts: bool = True
    requires_quarter_aligned: bool = False
    current_only: bool = False  # true only as at the extract date: history of the state is not in the data
    point_in_time: bool = False  # a balance at a date, not a flow: no period needed, balances from different dates are never added
    max_period_days: int | None = None
    windowed: bool = False  # fact SQL takes a `{windows}` relation: one row per window (one per month when split by month)
    caveats_by_dim: dict[str, list[str]] = {}  # extra caveats shown when the answer is split by that dimension
    unscoped_peer_aggregates: bool = False  # fact SQL may read the unscoped `*_all` CTEs, to aggregate peers (ratios only)
    dims: list[str] = []
    always_group_by: list[str] = []
    fact_sql: str = ""
    measures: list[Measure] = []
    caveats: list[str] = []

    @model_validator(mode="after")
    def _runnable_unless_retired(self):
        if not self.deprecated and not (self.ctes and self.fact_sql and self.measures and self.dims):
            raise ValueError(f"metric {self.id} needs ctes, dims, fact_sql and measures unless it is deprecated")
        if self.windowed != ("{windows}" in self.fact_sql):
            raise ValueError(f"metric {self.id}: windowed and a {{windows}} placeholder in fact_sql must go together")
        if self.deprecated and not self.deprecated_note:
            raise ValueError(f"deprecated metric {self.id} needs a deprecated_note")
        return self


class Catalog(BaseModel):
    ctes: dict[str, Cte]
    metrics: dict[str, Metric] = {}

    def domains(self, metric_id: str) -> set[str]:
        """Scope domains a metric reads, derived from the CTEs it uses, so access can never miss one."""
        return {c.scoped for c in self.closure(self.metrics[metric_id].ctes) if c.scoped}

    def closure(self, names: list[str]) -> list[Cte]:
        """The named CTEs and everything they depend on, dependencies first."""
        ordered: list[str] = []

        def visit(n: str):
            if n in ordered:
                return
            for dep in self.ctes[n].depends_on:
                visit(dep)
            ordered.append(n)

        for n in names:
            visit(n)
        return [self.ctes[n] for n in ordered]

    def with_clause(self, names: list[str], predicates: dict[str, str] | None = None, strict: bool = False) -> str:
        """WITH clause for `names`. `predicates` maps a scope domain to a SQL predicate;
        a scoped CTE becomes `<name>_all` plus a filtered `<name>`. Unfiltered unless `strict`,
        where a missing domain raises (fail closed)."""
        parts = []
        for c in self.closure(names):
            if c.scoped:
                parts.append(f"{c.name}_all as (\n{c.sql.strip()}\n)")
                pred = predicates[c.scoped] if strict else (predicates or {}).get(c.scoped, "true")
                parts.append(f"{c.name} as (select * from {c.name}_all where {pred})")
            else:
                parts.append(f"{c.name} as (\n{c.sql.strip()}\n)")
        return "with " + ",\n".join(parts)


def load_catalog(path: Path = SEMANTIC_DIR / "base.yaml", metrics_path: Path | None = SEMANTIC_DIR / "metrics.yaml") -> Catalog:
    raw = yaml.safe_load(path.read_text())
    ctes = {}
    for item in raw["ctes"]:
        c = Cte(**item)
        if c.name in ctes:
            raise ValueError(f"duplicate CTE {c.name}")
        ctes[c.name] = c
    for c in ctes.values():
        for dep in c.depends_on:
            if dep not in ctes:
                raise ValueError(f"CTE {c.name} depends on unknown CTE {dep}")
        if c.scoped and c.scoped not in SCOPE_DOMAINS:
            raise ValueError(f"CTE {c.name} has unknown scope domain {c.scoped}")
    metrics = {}
    if metrics_path and metrics_path.exists():
        for item in yaml.safe_load(metrics_path.read_text())["metrics"]:
            m = Metric(**item)
            if m.id in metrics:
                raise ValueError(f"duplicate metric {m.id}")
            for n in m.ctes:
                if n not in ctes:
                    raise ValueError(f"metric {m.id} uses unknown CTE {n}")
            for d in m.dims:
                if d not in DIM_EXPRS:
                    raise ValueError(f"metric {m.id} has unknown dim {d}")
            if not set(m.always_group_by) <= set(m.dims):
                raise ValueError(f"metric {m.id}: always_group_by must be in dims")
            metrics[m.id] = m
        for m in metrics.values():
            if m.pair_with and m.pair_with not in metrics:
                raise ValueError(f"metric {m.id} pairs with unknown metric {m.pair_with}")
    return Catalog(ctes=ctes, metrics=metrics)
