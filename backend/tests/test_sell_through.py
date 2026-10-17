from datetime import date

import pytest

from app import db
from app.access.permissions import AccessPolicy
from app.mapper.fake import FakeMapper
from app.mapper.schema import Filter, MapperOutput
from app.semantic.catalog import load_catalog
from app.semantic.compiler import CompileError, MetricQuery, compile_query
from app.semantic.periods import PeriodSpec
from app.service import AnalystService

cat = load_catalog()
policy = AccessPolicy.from_warehouse()
ALL = {d: "true" for d in ("sell_in", "returns", "targets", "dealer_scans", "receivables", "schemes_credits")}
SEP25, SEP24 = (date(2025, 9, 1), date(2025, 9, 30)), (date(2024, 9, 1), date(2024, 9, 30))
M = "sell_through_ratio"


@pytest.fixture(scope="module")
def con():
    return db.connect()


def run(con, period, group_by=(), filters=None, scope=None, catalog=cat):
    c = compile_query(MetricQuery(metric_id=M, start=period[0], end=period[1], group_by=list(group_by), filters=filters or {}), catalog, scope or ALL)
    cols, rows = db.run(con, c.sql)
    return [dict(zip(cols, r)) for r in rows]


def test_brs_september_falls_from_061_to_022_while_brc_holds_at_056_to_054(con):  # findings F2
    s = run(con, SEP25, filters={"sub_region": ["BR-South"]})[0]
    assert (round(s["ratio_prior_year"], 2), round(s["ratio"], 2)) == (0.61, 0.22)
    assert (round(s["peer_ratio_prior_year"], 2), round(s["peer_ratio"], 2)) == (0.56, 0.54)  # BR-C is the peer group
    assert s["early_warning"] is True and s["peer_territories"] == 4
    assert (s["scans"], s["sellin_packs"]) == (62_402, 288_970)  # F2 monthly table
    prior = run(con, SEP24, filters={"sub_region": ["BR-South"]})[0]
    assert (prior["scans"], prior["sellin_packs"]) == (113_175, 186_469)


def test_brc_is_not_flagged_and_its_peer_is_brs(con):
    c = run(con, SEP25, filters={"sub_region": ["BR-Center"]})[0]
    assert (round(c["ratio_prior_year"], 2), round(c["ratio"], 2)) == (0.56, 0.54)
    assert (round(c["peer_ratio_prior_year"], 2), round(c["peer_ratio"], 2)) == (0.61, 0.22)
    assert c["early_warning"] is False  # it fell about 4%, nowhere near the threshold


def test_a_region_wide_fall_is_not_flagged_when_the_peers_fell_too(con):
    # Whatever the data says, a flag needs BOTH a big own fall and a gap to peers; check the rule on the rows
    rows = run(con, SEP25, group_by=["territory"])
    flagged = [r for r in rows if r["early_warning"]]
    assert flagged, "expected the Brazil-South territories to be flagged"
    for r in flagged:
        assert r["change_vs_prior_year_pct"] <= -20 and r["change_vs_prior_year_pct"] - r["peer_change_pct"] <= -20
    for r in rows:
        if r["early_warning"] is False and r["peer_ratio"] is not None and r["change_vs_prior_year_pct"] <= -20:
            assert r["change_vs_prior_year_pct"] - r["peer_change_pct"] > -20  # fell a lot, but so did the peers


def test_peer_groups_follow_the_rule(con):
    peers = con.execute("select terr, list(peer order by peer) from (select a.territory_code terr, b.territory_code peer from territories a "
                        "join territories b on a.region_code = b.region_code and a.territory_code <> b.territory_code) group by terr").fetchall()
    assert len(peers) == 34
    rows = {r["territory"]: r for r in run(con, SEP25, group_by=["territory"])}
    assert rows["BR-S01"]["peer_territories"] == 4  # BR-C01 to BR-C04
    assert rows["NA-C01"]["peer_territories"] == 7  # NA has one sub-region: the other seven territories
    assert rows["IN-W01"]["peer_territories"] == 4  # IN-North-Central
    assert rows["IN-N01"]["peer_territories"] == 6  # IN-West-South
    assert all(r["peer_territories"] >= 3 for r in rows.values() if r["peer_territories"] is not None)


def test_no_peer_comparison_where_the_peers_would_be_inside_the_group(con):
    for kw in ({"filters": {"region": ["BR"]}},          # BR-S and BR-C together: peers are members
               {"filters": {"sub_region": ["NA"]}},      # whole region
               {}):                                       # everything
        r = run(con, SEP25, **kw)[0]
        assert r["peer_ratio"] is None and r["peer_territories"] is None and r["early_warning"] is None, kw
        assert r["ratio"] is not None


def test_min_three_peers_holds_for_every_territory(con):
    n = con.execute("select min(n) from (select a.territory_code, count(*) n from territories a join territories b "
                    "on a.region_code = b.region_code and a.territory_code <> b.territory_code "
                    "and (b.sub_region <> a.sub_region or (select count(distinct sub_region) from territories x where x.region_code = a.region_code) = 1) "
                    "group by 1)").fetchone()[0]
    assert n >= 3


def test_period_must_fit_in_a_year():
    with pytest.raises(CompileError) as e:
        compile_query(MetricQuery(metric_id=M, start=date(2025, 1, 1), end=date(2026, 3, 1)), cat, ALL)
    assert e.value.code == "period_too_long"


def test_reading_unscoped_data_needs_the_explicit_peer_flag():
    off = cat.model_copy(deep=True)
    off.metrics[M].unscoped_peer_aggregates = False
    with pytest.raises(CompileError) as e:
        compile_query(MetricQuery(metric_id=M, start=SEP25[0], end=SEP25[1]), off, ALL)
    assert e.value.code == "unscoped_read"
    assert [m.id for m in cat.metrics.values() if m.unscoped_peer_aggregates] == [M]
    assert all("_all" not in m.fact_sql for m in cat.metrics.values() if m.id != M)


# ---- decision A1: a TM sees own territory, own prior year, and peer RATIO only -------------------------------

ALLOWED_COLUMNS = {"scans", "sellin_packs", "ratio", "ratio_prior_year", "change_vs_prior_year_pct", "peer_ratio",
                   "peer_ratio_prior_year", "peer_change_pct", "peer_territories", "early_warning", "territory"}


def user_of(role, **attrs):
    return next(u for u in policy.users.values() if u.role == role and all(getattr(u, k) == v for k, v in attrs.items()))


def test_tm_gets_own_territory_and_a_peer_ratio_but_no_peer_volumes(con):
    tm = user_of("Territory Manager", territory="BR-S01")
    q = MetricQuery(metric_id=M, start=SEP25[0], end=SEP25[1], group_by=["territory"])
    auth = policy.authorize(tm, q, cat)
    assert auth.allowed
    c = compile_query(q, cat, auth.scope)
    cols, rows = db.run(con, c.sql)
    assert set(cols) == ALLOWED_COLUMNS                 # nothing like peer_scans or peer_packs leaves the query
    assert [r[cols.index("territory")] for r in rows] == ["BR-S01"]  # own territory only
    r = dict(zip(cols, rows[0]))
    assert r["peer_territories"] == 4
    # the peer ratio equals BR-Center's ratio computed by someone who may see BR-Center
    brc = run(con, SEP25, filters={"sub_region": ["BR-Center"]})[0]
    assert r["peer_ratio"] == pytest.approx(brc["ratio"], rel=1e-12) and r["peer_ratio_prior_year"] == pytest.approx(brc["ratio_prior_year"], rel=1e-12)
    # and the scope predicate is on the own-territory CTEs only
    assert "si_c as (select * from si_c_all where terr = 'BR-S01')" in c.sql
    assert "scans_t as (select * from scans_t_all where terr = 'BR-S01')" in c.sql
    assert "from scans_t_all" in c.sql and "from si_c_all" in c.sql  # the peer aggregation reads the unscoped copies


def test_tm_still_cannot_ask_about_a_peer_directly():
    tm = user_of("Territory Manager", territory="BR-S01")
    for f in ({"territory": ["BR-C01"]}, {"sub_region": ["BR-Center"]}):
        assert policy.authorize(tm, MetricQuery(metric_id=M, start=SEP25[0], end=SEP25[1], filters=f), cat).denial.code == "out_of_scope"


def test_quantity_only_roles_can_ask_for_sell_through():
    for role in ("Field Agronomist", "Loyalty Program Manager"):
        assert policy.authorize(user_of(role), MetricQuery(metric_id=M, start=SEP25[0], end=SEP25[1]), cat).allowed, role
    assert policy.authorize(user_of("Key Account Manager"), MetricQuery(metric_id=M, start=SEP25[0], end=SEP25[1]), cat).denial.code == "no_access"


def test_service_sentence_for_the_flagged_case(tmp_path):
    q = "sell-through for Brazil South in September 2025"
    out = MapperOutput(kind="metric", metric_ids=[M], period=PeriodSpec(type="month", year=2025, month=9),
                       filters=[Filter(dim="sub_region", values=["BR-South"])])
    svc = AnalystService(FakeMapper({q: out}), catalog=cat, policy=policy, requests_path=tmp_path / "r.jsonl", audit_path=tmp_path / "a.jsonl")
    a = svc.ask(user_of("Regional Sales Manager", sub_region="BR-South").user_id, q)
    assert a.status == "answered"
    assert a.sentence.startswith("Sell-through for Sep 2025: 0.22 scans per pack sold in (62,402 scans on 288,970 packs). "
                                 "Same dates a year earlier: 0.61 (-64%). Peer territories (4): 0.54, was 0.56 (-4%). Early warning:")
    assert any("Only enrolled dealers scan" in c for c in a.caveats)
    assert {f.table for f in a.freshness} >= {"sell_in_orders", "dealer_scans"}
