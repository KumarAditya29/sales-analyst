from datetime import date

import pytest

from app import db
from app.access.permissions import AccessPolicy
from app.guard.sql_guard import validate
from app.semantic.catalog import load_catalog
from app.semantic.compiler import MetricQuery, compile_query

cat = load_catalog()
policy = AccessPolicy.from_warehouse()
FY26 = (date(2025, 10, 1), date(2026, 9, 30))
FY26_Q = FY26
ALLOWED = {t for c in cat.ctes.values() for t in c.tables}
BASE = set(cat.ctes) | {f"{c.name}_all" for c in cat.ctes.values() if c.scoped}
DOMAINS = ["sell_in", "returns", "targets", "dealer_scans", "receivables", "schemes_credits", "weather"]


def user_of(role, **attrs):
    return next(u for u in policy.users.values() if u.role == role and all(getattr(u, k) == v for k, v in attrs.items()))


def q(metric, **kw):
    return MetricQuery(metric_id=metric, start=FY26[0], end=FY26[1], **kw)


# ---- the matrix, as parsed -------------------------------------------------------------------------

EXPECTED = {  # role -> {domain: (level, amounts_allowed)}, spot checks taken straight from permission_matrix.csv
    "Chief Digital Officer": {"sell_in": ("global", True), "receivables": ("none", True)},
    "Global Sales Head": {"receivables": ("global", True), "targets": ("global", True)},
    "Regional Sales Manager": {"sell_in": ("sub_region", True), "weather": ("global", True), "targets": ("sub_region", True)},
    "Regional Finance Controller": {"receivables": ("region", True), "sell_in": ("region", True)},
    "Territory Manager": {"targets": ("territory", True), "receivables": ("territory", True)},
    "Key Account Manager": {"sell_in": ("distributors", True), "targets": ("none", True), "dealer_scans": ("none", True)},
    "Field Agronomist": {"sell_in": ("territory", False), "dealer_scans": ("territory", True), "receivables": ("none", True),
                         "schemes_credits": ("none", True), "targets": ("none", True), "returns": ("none", True)},
    "Sales Operations Analyst": {"sell_in": ("region", True), "receivables": ("none", True), "targets": ("region", True)},
    "Loyalty Program Manager": {"sell_in": ("region", False), "dealer_scans": ("region", True), "returns": ("none", True)},
}


@pytest.mark.parametrize("role", EXPECTED)
def test_matrix_levels_and_quantity_only_flags(role):
    u = user_of(role)
    for domain, (level, amounts) in EXPECTED[role].items():
        a = policy.domain_access(u, domain)
        assert a.level == level, (role, domain)
        if level != "none":
            assert a.amounts_allowed == amounts, (role, domain)


def test_every_user_role_is_in_the_matrix_and_has_what_its_scope_needs():
    assert len(policy.users) == 100
    for u in policy.users.values():
        for d in DOMAINS:
            a = policy.domain_access(u, d)
            if a.level in {"region", "sub_region", "territory", "distributors"}:
                assert a.predicate != "false", f"{u.user_id} {u.role} {d} would fail closed: missing attribute"


# ---- all 100 users x all metrics: scope is in the SQL and in the rows -----------------------------------

@pytest.mark.parametrize("metric,dim", [("sales_gross", "territory"), ("net_sales", "territory"), ("target_achievement", "territory"),
                                         ("sales_packs", "territory"), ("returns", "territory"),
                                         ("achievement_net_of_later_returns", "territory"), ("sell_through_ratio", "territory"),
                                         ("overdue", "territory"), ("receivables_outstanding", "territory"), ("disputed", "territory"), ("credits_pending", "territory"),
                                         ("return_rate_period", "territory"), ("credit_issue_days", "territory"), ("return_rate_season", "territory")])
def test_every_user_only_gets_rows_inside_their_scope(metric, dim):
    con = db.connect()
    allowed_n = denied_n = 0
    for u in policy.users.values():
        auth = policy.authorize(u, q(metric, group_by=[dim]), cat)
        if not auth.allowed:
            denied_n += 1
            assert auth.denial.message and auth.denial.detail["user_id"] == u.user_id
            continue
        allowed_n += 1
        sql = compile_query(q(metric, group_by=[dim]), cat, auth.scope).sql
        for domain, pred in auth.scope.items():
            if pred != "true":
                assert pred in sql, (u.user_id, domain)
        sql = validate(sql, ALLOWED, base_ctes=BASE)
        cur = con.execute(sql)
        cols = [d[0] for d in cur.description]
        seen = {r[cols.index(dim)] for r in cur.fetchall()}
        for domain in cat.domains(metric):
            a = policy.domain_access(u, domain)
            if a.territories is not None:
                assert seen <= a.territories, (u.user_id, u.role, domain, seen - a.territories)
            else:  # KAM: territories of the assigned distributors only
                mine = {r[0] for r in con.execute(
                    f"select distinct territory_code from distributors where distributor_id in ({', '.join(repr(i) for i in policy.kam[u.user_id])})").fetchall()}
                assert seen <= mine, (u.user_id, seen - mine)
    assert allowed_n > 0 and denied_n > 0


# ---- the scenarios from the plan ---------------------------------------------------------------------------

def test_tm_cannot_ask_about_another_territory_and_gets_a_clear_reason():
    tm = user_of("Territory Manager", territory="BR-S01")
    ok = policy.authorize(tm, q("sales_gross", filters={"territory": ["BR-S01"]}), cat)
    assert ok.allowed and ok.scope["sell_in"] == "terr = 'BR-S01'"
    for f in ({"territory": ["BR-S02"]}, {"sub_region": ["BR-South"]}, {"region": ["BR"]}):
        d = policy.authorize(tm, q("sales_gross", filters=f), cat)
        assert not d.allowed and d.denial.code == "out_of_scope" and "your territory (BR-S01)" in d.denial.message


def test_refusals_say_what_the_user_can_ask_about():
    tm = user_of("Territory Manager", territory="BR-S01")
    msg = policy.authorize(tm, q("sales_gross", filters={"territory": ["BR-S02"]}), cat).denial.message
    assert msg.endswith("which is outside it. You can ask about BR-S01.")
    rm = user_of("Regional Sales Manager", sub_region="IN-West-South")
    msg = policy.authorize(rm, q("sales_gross", filters={"region": ["BR"]}), cat).denial.message
    assert msg.endswith("You can ask about sub-region IN-West-South (IN-S01, IN-S02, IN-S03, IN-W01, IN-W02, IN-W03).")
    soa = user_of("Sales Operations Analyst", region="BR")
    msg = policy.authorize(soa, q("sales_gross", filters={"region": ["IN"]}), cat).denial.message
    assert msg.endswith("You can ask about region BR.")


def test_tm_cannot_see_other_territories_targets_or_achievement():
    tm = user_of("Territory Manager", territory="BR-S01")
    assert not policy.authorize(tm, q("target_achievement", filters={"territory": ["BR-S02"]}), cat).allowed
    assert policy.authorize(tm, q("target_achievement"), cat).scope["targets"] == "terr = 'BR-S01'"


def test_rm_sees_own_sub_region_only():
    rm = user_of("Regional Sales Manager", sub_region="BR-South")
    assert policy.authorize(rm, q("sales_gross", filters={"sub_region": ["BR-South"]}), cat).allowed
    assert policy.authorize(rm, q("sales_gross", filters={"territory": ["BR-S03"]}), cat).allowed
    for f in ({"sub_region": ["BR-Center"]}, {"region": ["BR"]}, {"territory": ["BR-C01"]}):
        assert policy.authorize(rm, q("sales_gross", filters=f), cat).denial.code == "out_of_scope"


def test_field_agronomist_gets_quantities_not_amounts():
    fa = user_of("Field Agronomist")
    d = policy.authorize(fa, q("sales_gross"), cat)
    assert not d.allowed and d.denial.code == "amounts_not_allowed"
    assert d.denial.message.endswith("instead.") and "Sales (packs)" in d.denial.message and "Sell-through" in d.denial.message
    ok = policy.authorize(fa, q("sales_packs"), cat)
    assert ok.allowed and ok.scope["sell_in"] == f"terr = '{fa.territory}'"


def test_quantity_only_roles_can_ask_for_packs_but_not_for_value():
    for role in ("Field Agronomist", "Loyalty Program Manager"):
        u = user_of(role)
        assert policy.authorize(u, q("sales_packs"), cat).allowed, role
        assert policy.authorize(u, q("sales_gross"), cat).denial.code == "amounts_not_allowed", role
        assert policy.authorize(u, q("net_sales"), cat).denial.code in {"no_access", "amounts_not_allowed"}, role
    assert not policy.authorize(user_of("BI Analyst"), q("sales_packs"), cat).allowed


def test_cdo_sees_aggregates_but_not_distributors_or_receivables():
    cdo = user_of("Chief Digital Officer")
    assert policy.authorize(cdo, q("sales_gross", group_by=["region"]), cat).allowed
    assert policy.authorize(cdo, q("sales_gross", group_by=["distributor"]), cat).denial.code == "aggregates_only"
    assert policy.domain_access(cdo, "receivables").level == "none"


def test_kam_sees_only_assigned_distributors_and_no_targets():
    kam = next(u for u in policy.users.values() if u.role == "Key Account Manager")
    a = policy.authorize(kam, q("sales_gross", group_by=["distributor"]), cat)
    assert a.allowed and all(i in a.scope["sell_in"] for i in policy.kam[kam.user_id])
    assert policy.authorize(kam, q("target_achievement"), cat).denial.code == "no_access"


def test_sales_ops_analyst_has_no_receivables_and_stays_in_region():
    soa = user_of("Sales Operations Analyst", region="BR")
    assert policy.domain_access(soa, "receivables").level == "none"
    assert policy.authorize(soa, q("sales_gross", filters={"region": ["IN"]}), cat).denial.code == "out_of_scope"
    assert policy.authorize(soa, q("net_sales", filters={"region": ["BR"]}), cat).allowed


def test_loyalty_manager_is_quantity_only_and_loyalty_schemes_only():
    lpm = user_of("Loyalty Program Manager")
    assert policy.authorize(lpm, q("net_sales"), cat).denial.code == "no_access"  # returns: no row
    assert policy.authorize(lpm, q("sales_gross"), cat).denial.code == "amounts_not_allowed"
    a = policy.domain_access(lpm, "schemes_credits")
    assert a.level == "region" and a.predicate.endswith("and scheme_type = 'Loyalty'")


def test_bi_analyst_is_refused_business_questions():
    bi = user_of("BI Analyst")
    d = policy.authorize(bi, q("sales_gross"), cat)
    assert not d.allowed and d.denial.code == "business_questions_not_allowed"


def test_global_roles_see_everything_with_no_filter_in_the_sql():
    for role in ("Global Sales Head", "Global Finance Controller"):
        a = policy.authorize(user_of(role), q("net_sales"), cat)
        assert a.allowed and set(a.scope.values()) == {"true"}


def test_missing_scope_attribute_fails_closed():
    from app.access.permissions import User
    ghost = User(user_id="UX", role="Territory Manager")  # no territory
    a = policy.authorize(ghost, q("sales_gross"), cat)
    assert a.allowed and a.scope["sell_in"] == "false"
    con = db.connect()
    cols, rows = db.run(con, compile_query(q("sales_gross"), cat, a.scope).sql)
    assert rows == []


def test_credit_level_detail_is_distributor_level_so_the_cdo_gets_totals_only():
    cdo = user_of("Chief Digital Officer")
    assert policy.authorize(cdo, q("credits_pending", group_by=["region"]), cat).allowed
    assert policy.authorize(cdo, q("credits_pending", group_by=["credit"]), cat).denial.code == "aggregates_only"
    assert policy.authorize(cdo, q("credits_pending", group_by=["distributor"]), cat).denial.code == "aggregates_only"


def test_pending_credits_follow_the_schemes_credits_scope():
    tm = user_of("Territory Manager", territory="IN-W01")
    a = policy.authorize(tm, q("credits_pending", group_by=["credit"]), cat)
    assert a.allowed and a.scope["schemes_credits"] == "terr = 'IN-W01'"
    lpm = user_of("Loyalty Program Manager")
    assert policy.authorize(lpm, q("credits_pending"), cat).scope["schemes_credits"].endswith("and scheme_type = 'Loyalty'")
    assert policy.authorize(user_of("Field Agronomist"), q("credits_pending"), cat).denial.code == "no_access"
