from pathlib import Path

import yaml
from pydantic import BaseModel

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


class Catalog(BaseModel):
    ctes: dict[str, Cte]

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

    def with_clause(self, names: list[str], predicates: dict[str, str] | None = None) -> str:
        """WITH clause for `names`. `predicates` maps a scope domain to a SQL predicate;
        a scoped CTE becomes `<name>_all` plus a filtered `<name>`. Without predicates nothing is filtered."""
        parts = []
        for c in self.closure(names):
            if c.scoped:
                parts.append(f"{c.name}_all as (\n{c.sql.strip()}\n)")
                pred = (predicates or {}).get(c.scoped, "true")
                parts.append(f"{c.name} as (select * from {c.name}_all where {pred})")
            else:
                parts.append(f"{c.name} as (\n{c.sql.strip()}\n)")
        return "with " + ",\n".join(parts)


def load_catalog(path: Path = SEMANTIC_DIR / "base.yaml") -> Catalog:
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
    return Catalog(ctes=ctes)
