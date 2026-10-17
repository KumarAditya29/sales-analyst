"""Role-based access, enforced in code from pack/data/permission_matrix.csv (never in the prompt).

Resolution (doc 07): a specific (role, domain) row overrides the `*` row; no row means no access.
Scope comes from the user's own region, sub-region or territory, or from distributors.kam_user_id for KAMs.
A scope level whose attribute is missing on the user fails closed (predicate `false`).
"""
import csv
from typing import Literal

from pydantic import BaseModel

from app import db
from app.config import PERMISSION_MATRIX_PATH
from app.semantic.catalog import Catalog
from app.semantic.compiler import MetricQuery, sql_literal

Level = Literal["global", "region", "sub_region", "territory", "distributors", "none"]
LEVELS: dict[str, Level] = {
    "global": "global", "own region": "region", "own sub-region": "sub_region",
    "own territory": "territory", "assigned distributors": "distributors", "none": "none",
}
DOMAIN_TEXT = {
    "sell_in": "sales (sell-in)", "returns": "returns", "targets": "targets", "dealer_scans": "dealer scans",
    "receivables": "receivables", "schemes_credits": "scheme credits", "weather": "weather",
}


class User(BaseModel):
    user_id: str
    role: str
    region: str | None = None
    sub_region: str | None = None
    territory: str | None = None


class DomainAccess(BaseModel):
    domain: str
    level: Level
    predicate: str  # SQL over the boundary CTE columns (region, sub_region, terr, distributor_id, ...)
    label: str  # human text for the answer's filter line
    amounts_allowed: bool = True
    aggregates_only: bool = False
    territories: frozenset[str] | None = None  # territories in scope; None when scope is by distributor
    note: str = ""


class Denial(BaseModel):
    code: str  # no_access | amounts_not_allowed | aggregates_only | out_of_scope | business_questions_not_allowed
    message: str
    log_reason: str = "denied"
    detail: dict = {}
    can_ask: list[str] = []  # what the user can ask about instead; the same items the message names


class Authorization(BaseModel):
    allowed: bool
    scope: dict[str, str] = {}
    labels: list[str] = []
    denial: Denial | None = None


def _flags(note: str) -> dict:
    n = note.lower()
    return {
        "amounts_allowed": "quantities only" not in n,
        "aggregates_only": "aggregates only" in n,
        "loyalty_only": "loyalty schemes only" in n,
        "no_business_questions": "not for business questions" in n,
    }


class AccessPolicy:
    def __init__(self, matrix: list[dict], users: dict[str, User], kam: dict[str, list[str]],
                 territories: dict[str, tuple[str, str]], dist_region: dict[str, str] | None = None,
                 dist_info: dict[str, dict] | None = None):
        self.dist_region = dist_region or {}  # distributor_id -> region
        self.dist_info = dist_info or {}  # distributor_id -> name, tier, territory, region, sub_region, currency
        self.matrix = matrix
        self.users = users
        self.kam = kam  # user_id -> assigned distributor ids
        self.territories = territories  # code -> (region, sub_region)

    @classmethod
    def from_warehouse(cls) -> "AccessPolicy":
        with open(PERMISSION_MATRIX_PATH, newline="") as f:
            matrix = list(csv.DictReader(f))
        con = db.connect()
        users = {
            r[0]: User(user_id=r[0], role=r[1], region=r[2], sub_region=r[3], territory=r[4])
            for r in con.execute("select user_id, role, region, sub_region, territory_code from users_and_roles").fetchall()
        }
        kam: dict[str, list[str]] = {}
        for did, uid in con.execute("select distributor_id, kam_user_id from distributors where kam_user_id is not null").fetchall():
            kam.setdefault(uid, []).append(did)
        terr = {r[0]: (r[1], r[2]) for r in con.execute("select territory_code, region_code, sub_region from territories").fetchall()}
        dist_region = dict(con.execute("select distributor_id, region_code from distributors").fetchall())
        dist_info = {
            r[0]: {"id": r[0], "name": r[1], "tier": r[2], "territory": r[3], "region": r[4], "sub_region": r[5], "currency": r[6]}
            for r in con.execute("""select d.distributor_id, d.distributor_name, d.tier, d.territory_code, d.region_code, t.sub_region, d.currency
                                    from distributors d join territories t on t.territory_code = d.territory_code""").fetchall()
        }
        return cls(matrix, users, kam, terr, dist_region, dist_info)

    def user(self, user_id: str) -> User | None:
        return self.users.get(user_id)

    def _row(self, role: str, domain: str) -> dict | None:
        rows = [r for r in self.matrix if r["role"] == role]
        return next((r for r in rows if r["data_domain"] == domain), None) or next((r for r in rows if r["data_domain"] == "*"), None)

    def business_questions_allowed(self, role: str) -> bool:
        return not any(_flags(r["notes"])["no_business_questions"] for r in self.matrix if r["role"] == role)

    def domain_access(self, user: User, domain: str) -> DomainAccess:
        row = self._row(user.role, domain)
        if row is None:
            return DomainAccess(domain=domain, level="none", predicate="false", label="no access", amounts_allowed=False)
        level = LEVELS[row["access_scope"].strip().lower()]
        fl = _flags(row["notes"])
        terrs: frozenset[str] | None = None
        if level == "global":
            pred, label, terrs = "true", "all data (global)", frozenset(self.territories)
        elif level == "region":
            pred = f"region = {sql_literal(user.region)}" if user.region else "false"
            label = f"your region ({user.region})"
            terrs = frozenset(t for t, (r, _) in self.territories.items() if r == user.region)
        elif level == "sub_region":
            pred = f"sub_region = {sql_literal(user.sub_region)}" if user.sub_region else "false"
            label = f"your sub-region ({user.sub_region})"
            terrs = frozenset(t for t, (_, s) in self.territories.items() if s == user.sub_region)
        elif level == "territory":
            pred = f"terr = {sql_literal(user.territory)}" if user.territory else "false"
            label = f"your territory ({user.territory})"
            terrs = frozenset([user.territory]) if user.territory else frozenset()
        elif level == "distributors":
            ids = self.kam.get(user.user_id, [])
            pred = f"distributor_id in ({', '.join(sql_literal(i) for i in ids)})" if ids else "false"
            label = f"your {len(ids)} assigned distributors"
        else:
            pred, label = "false", "no access"
        if fl["loyalty_only"] and domain == "schemes_credits":
            pred = f"({pred}) and scheme_type = 'Loyalty'"
            label += ", loyalty schemes only"
        return DomainAccess(domain=domain, level=level, predicate=pred, label=label, amounts_allowed=fl["amounts_allowed"],
                            aggregates_only=fl["aggregates_only"], territories=terrs, note=row["notes"])

    def distributor_in_scope(self, user: User, domain: str, distributor_id: str) -> bool:
        """Is this distributor inside the user's scope for this domain? (Row filters do the same job inside SQL.)"""
        a, d = self.domain_access(user, domain), self.dist_info.get(distributor_id)
        if d is None or a.level == "none":
            return False
        return {"global": True, "region": d["region"] == user.region, "sub_region": d["sub_region"] == user.sub_region,
                "territory": d["territory"] == user.territory,
                "distributors": distributor_id in self.kam.get(user.user_id, [])}[a.level]

    def _can_ask(self, user: User, a: DomainAccess) -> list[str]:
        """What this user can ask about, in their own terms, for an out-of-scope refusal."""
        if a.level == "territory":
            return [user.territory]
        if a.level == "sub_region":
            return [f"sub-region {user.sub_region}", *sorted(a.territories or [])]
        if a.level == "region":
            return [f"region {user.region}"]
        return []

    @staticmethod
    def _can_ask_text(items: list[str], level: str) -> str:
        if not items:
            return ""
        if level == "sub_region":  # the first item is the sub-region, the rest are its territories
            return f"You can ask about {items[0]} ({', '.join(items[1:])})."
        return f"You can ask about {items[0]}."

    def _alternatives(self, user: User, catalog: Catalog) -> list[str]:
        """Metrics the user's role can see even though it cannot see amounts (e.g. packs instead of sales value)."""
        return [m.name for m in catalog.metrics.values()
                if not m.deprecated and not m.amounts
                and all(self.domain_access(user, d).level != "none" for d in catalog.domains(m.id))]

    def _implied_territories(self, filters: dict[str, list[str]]) -> set[str] | None:
        """Territories a query's region / sub_region / territory filters can reach (they are ANDed). None if unfiltered."""
        sets = []
        for dim, col in (("region", 0), ("sub_region", 1)):
            if filters.get(dim):
                sets.append({t for t, rs in self.territories.items() if rs[col] in filters[dim]})
        if filters.get("territory"):
            sets.append({t for t in filters["territory"] if t in self.territories})
        return set.intersection(*sets) if sets else None

    def regions(self, user: User, domains: list[str], filters: dict[str, list[str]]) -> set[str]:
        """Regions a question can reach: the user's scope for these domains, narrowed by the region, sub-region and
        territory filters. Used to decide which regions' freshness matters for the answer."""
        implied = self._implied_territories(filters)
        out: set[str] = set()
        for d in domains:
            a = self.domain_access(user, d)
            if a.level == "none":
                continue
            if a.territories is None:  # KAM: regions of the assigned distributors
                out |= {self.dist_region[i] for i in self.kam.get(user.user_id, []) if i in self.dist_region}
                if filters.get("region"):
                    out &= set(filters["region"])
            else:
                reach = a.territories if implied is None else a.territories & implied
                out |= {self.territories[t][0] for t in reach}
        return out

    def authorize(self, user: User, query: MetricQuery, catalog: Catalog) -> Authorization:
        metric = catalog.metrics[query.metric_id]
        who = f"{user.role}"
        if not self.business_questions_allowed(user.role):
            return self._deny("business_questions_not_allowed",
                              f"Your role ({who}) has service access for maintenance and is not for business questions.", user, [])
        domains = sorted(catalog.domains(query.metric_id))
        accesses = {d: self.domain_access(user, d) for d in domains}
        for d, a in accesses.items():
            if a.level == "none":
                return self._deny("no_access", f"Your role ({who}) has no access to {DOMAIN_TEXT[d]} data, which {metric.name} needs.", user, domains)
        for d, a in accesses.items():
            if metric.amounts and not a.amounts_allowed:
                alts = self._alternatives(user, catalog)
                instead = f" You can ask about {', '.join(alts)} instead." if alts else ""
                return self._deny("amounts_not_allowed",
                                  f"Your role ({who}) can see {DOMAIN_TEXT[d]} quantities only, not amounts, and {metric.name} is an amount.{instead}",
                                  user, domains, can_ask=alts)
            if a.aggregates_only and any(d in query.group_by or d in query.filters for d in ("distributor", "credit")):
                return self._deny("aggregates_only", f"Your role ({who}) sees aggregates only, not distributor-level figures.", user, domains)
        implied = self._implied_territories(query.filters)
        if implied is not None:
            for d, a in accesses.items():
                if a.territories is not None and not implied <= a.territories:
                    asked = ", ".join(f"{dim.replace('_', ' ')} {', '.join(vals)}" for dim, vals in query.filters.items()
                                      if dim in ("region", "sub_region", "territory"))
                    items = self._can_ask(user, a)
                    return self._deny("out_of_scope",
                                      f"Your role ({who}) can see {DOMAIN_TEXT[d]} for {a.label} only. "
                                      f"That question is about {asked}, which is outside it. {self._can_ask_text(items, a.level)}".rstrip(),
                                      user, domains, can_ask=items)
        return Authorization(allowed=True, scope={d: a.predicate for d, a in accesses.items()},
                             labels=sorted({a.label for a in accesses.values()}))

    @staticmethod
    def _deny(code: str, message: str, user: User, domains: list[str], can_ask: list[str] | None = None) -> Authorization:
        return Authorization(allowed=False, denial=Denial(code=code, message=message, can_ask=can_ask or [],
                             detail={"user_id": user.user_id, "role": user.role, "domains": domains}))
