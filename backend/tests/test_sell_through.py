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
    assert s["peer_territories"] == 4
    assert (s["sub_region_rank"], s["sub_regions_ranked"], round(s["lead_over_next_pts"])) == (1, 4, 59)  # furthest behind of the four
    assert (s["scans"], s["sellin_packs"]) == (62_402, 288_970)  # F2 monthly table
    prior = run(con, SEP24, filters={"sub_region": ["BR-South"]})[0]
    assert (prior["scans"], prior["sellin_packs"]) == (113_175, 186_469)


def test_brc_is_not_flagged_and_its_peer_is_brs(con):
    c = run(con, SEP25, filters={"sub_region": ["BR-Center"]})[0]
    assert (round(c["ratio_prior_year"], 2), round(c["ratio"], 2)) == (0.56, 0.54)
    assert (round(c["peer_ratio_prior_year"], 2), round(c["peer_ratio"], 2)) == (0.61, 0.22)
    assert (c["sub_region_rank"], c["sub_regions_ranked"]) == (4, 4) and c["lead_over_next_pts"] is None  # the best of the four


MONTHS = [(2025 + (6 + i) // 12, (6 + i) % 12 + 1) for i in range(14)]  # Jul 2025 .. Aug 2026


def month(y, m):
    import calendar
    return date(y, m, 1), date(y, m, calendar.monthrange(y, m)[1])


def test_bridge_ranks_for_br_south_in_jul_to_oct_2025(con):  # notes/research.md: worst in Aug, Sep, Oct 2025, the best of four in July
    got = {}
    for y, m in [(2025, 7), (2025, 8), (2025, 9), (2025, 10)]:
        r = next(x for x in run(con, month(y, m), group_by=["sub_region"]) if x["sub_region"] == "BR-South")
        got[m] = (r["sub_region_rank"], r["sub_regions_ranked"], round(r["lead_over_next_pts"]) if r["lead_over_next_pts"] is not None else None)
    assert got == {7: (4, 4, None), 8: (1, 4, 13), 9: (1, 4, 59), 10: (1, 4, 38)}


def test_sql_ranks_equal_an_independent_recomputation_for_every_month(con):
    """Rank sub-regions by the milder of (own fall, fall against peers); recompute from the sub-regions' own and peer changes."""
    for y, m in MONTHS:
        rows = {r["sub_region"]: r for r in run(con, month(y, m), group_by=["sub_region"])}
        with_peers = {k: r for k, r in rows.items() if r["peer_ratio"] is not None}
        assert set(with_peers) == {"BR-South", "BR-Center", "IN-North-Central", "IN-West-South"}
        w = {k: max(r["change_vs_prior_year_pct"], r["change_vs_prior_year_pct"] - r["peer_change_pct"]) for k, r in with_peers.items()}
        order = sorted(w, key=w.get)
        for i, k in enumerate(order):
            r = rows[k]
            assert r["sub_region_rank"] == i + 1 and r["sub_regions_ranked"] == 4, (y, m, k)
            expected = w[order[i + 1]] - w[k] if i + 1 < len(order) else None
            assert (r["lead_over_next_pts"] is None) if expected is None else r["lead_over_next_pts"] == pytest.approx(expected, abs=1e-6), (y, m, k)
        for k in ("NA", "EU"):  # no peer sub-region: ratios only, no rank
            assert rows[k]["sub_region_rank"] is None and rows[k]["peer_ratio"] is None


def test_there_is_no_alert_flag_any_more(con):
    r = run(con, SEP25, filters={"sub_region": ["BR-South"]})[0]
    assert "early_warning" not in r
    assert not any("early_warning" == m.name for m in cat.metrics[M].measures)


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
        assert r["peer_ratio"] is None and r["peer_territories"] is None and r["sub_region_rank"] is None, kw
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
                   "peer_ratio_prior_year", "peer_change_pct", "peer_territories", "sub_region_rank", "sub_regions_ranked", "lead_over_next_pts",
                   "territory"}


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
    assert r["sub_region_rank"] is None and r["sub_regions_ranked"] is None and r["lead_over_next_pts"] is None  # a territory gets no rank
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


def ask_sentence(tmp_path, user, filters=()):
    q = "sell-through in September 2025"
    out = MapperOutput(kind="metric", metric_ids=[M], period=PeriodSpec(type="month", year=2025, month=9), filters=list(filters))
    svc = AnalystService(FakeMapper({q: out}), catalog=cat, policy=policy, requests_path=tmp_path / "r.jsonl", audit_path=tmp_path / "a.jsonl")
    return svc.ask(user.user_id, q)


def test_a_global_role_sees_the_full_rank_in_the_sentence(tmp_path):
    a = ask_sentence(tmp_path, user_of("Global Sales Head"), [Filter(dim="sub_region", values=["BR-South"])])
    assert a.status == "answered"
    assert a.sentence == ("Sell-through for Sep 2025: 0.22 scans per pack sold in (62,402 scans on 288,970 packs). "
                          "Same dates a year earlier: 0.61 (-64%). Peer territories (4): 0.54, was 0.56 (-4%). "
                          "Among the 4 sub-regions in your scope that have peers it ranks 1 of 4 on combined gap (1 = furthest behind), 59 points worse than the next.")
    assert any("indicative, not an alert" in c for c in a.caveats)
    assert {f.table for f in a.freshness} >= {"sell_in_orders", "dealer_scans"}


def test_a_one_sub_region_manager_gets_the_ratios_and_peer_comparison_but_no_rank(tmp_path):  # decision F9, the stricter option
    a = ask_sentence(tmp_path, user_of("Regional Sales Manager", sub_region="BR-South"))
    assert a.status == "answered" and "ranks" not in a.sentence
    assert a.sentence == ("Sell-through for Sep 2025: 0.22 scans per pack sold in (62,402 scans on 288,970 packs). "
                          "Same dates a year earlier: 0.61 (-64%). Peer territories (4): 0.54, was 0.56 (-4%).")


def scoped_rows(user, period=SEP25, group_by=("sub_region",)):
    q = MetricQuery(metric_id=M, start=period[0], end=period[1], group_by=list(group_by))
    auth = policy.authorize(user, q, cat)
    assert auth.allowed
    cols, rows = db.run(db.connect(), compile_query(q, cat, auth.scope).sql)
    return {r[cols.index("sub_region")]: dict(zip(cols, r)) for r in rows}


def test_a_region_scoped_role_ranks_only_the_sub_regions_it_can_see(con):
    rows = scoped_rows(user_of("Sales Operations Analyst", region="BR"))
    assert set(rows) == {"BR-South", "BR-Center"}
    s, c = rows["BR-South"], rows["BR-Center"]
    assert (s["sub_region_rank"], s["sub_regions_ranked"]) == (1, 2) and (c["sub_region_rank"], c["sub_regions_ranked"]) == (2, 2)
    # combined gap = milder of (own fall, fall against peers); lead = the next one's score minus this one's
    w = {k: max(r["change_vs_prior_year_pct"], r["change_vs_prior_year_pct"] - r["peer_change_pct"]) for k, r in rows.items()}
    assert s["lead_over_next_pts"] == pytest.approx(w["BR-Center"] - w["BR-South"], abs=1e-6) and c["lead_over_next_pts"] is None
    assert s["peer_ratio"] is not None  # the peer ratio comparison (decision A1) is unchanged
    india = scoped_rows(user_of("Sales Operations Analyst", region="IN"))
    assert set(india) == {"IN-North-Central", "IN-West-South"} and {r["sub_regions_ranked"] for r in india.values()} == {2}


def test_the_rank_never_includes_a_sub_region_outside_the_scope(con):
    for role, attrs, n_expected in (("Global Sales Head", {}, 4), ("Chief Digital Officer", {}, 4), ("Regional Finance Controller", {"region": "IN"}, 2),
                                    ("Loyalty Program Manager", {"region": "BR"}, 2)):
        rows = scoped_rows(user_of(role, **attrs))
        ranked = {k: r for k, r in rows.items() if r["sub_region_rank"] is not None}
        assert {r["sub_regions_ranked"] for r in ranked.values()} == {n_expected}, role
        assert sorted(r["sub_region_rank"] for r in ranked.values()) == list(range(1, n_expected + 1)), role
    for sub in ("BR-South", "IN-West-South", "NA"):  # one sub-region in scope: no rank at all
        rm = user_of("Regional Sales Manager", sub_region=sub)
        assert all(r["sub_region_rank"] is None and r["lead_over_next_pts"] is None for r in scoped_rows(rm).values())


def test_a_tm_and_a_na_manager_see_comparisons_but_no_rank(tmp_path):
    for role_attrs, filters in (({"role": "Territory Manager", "territory": "BR-S01"}, []),
                                ({"role": "Regional Sales Manager", "sub_region": "NA"}, [])):
        q = "sell-through in September 2025"
        out = MapperOutput(kind="metric", metric_ids=[M], period=PeriodSpec(type="month", year=2025, month=9), filters=filters)
        svc = AnalystService(FakeMapper({q: out}), catalog=cat, policy=policy, requests_path=tmp_path / "r.jsonl", audit_path=tmp_path / "a.jsonl")
        a = svc.ask(user_of(role_attrs.pop("role"), **role_attrs).user_id, q)
        assert a.status == "answered" and "ranks" not in a.sentence and "Same dates a year earlier" in a.sentence


# ---- split by month (assumption F5): each month is its own window ------------------------------------------------
JUL25_MAR26 = (date(2025, 7, 1), date(2026, 3, 31))


def test_month_split_matches_the_single_month_answers(con):  # findings F2: Sep 2025 = 0.22 against 0.61, peers 0.54 against 0.56
    by_month = {r["month"]: r for r in run(con, JUL25_MAR26, group_by=["month"], filters={"sub_region": ["BR-South"]})}
    assert sorted(by_month) == [date(2025, 7, 1), date(2025, 8, 1), date(2025, 9, 1), date(2025, 10, 1), date(2025, 11, 1),
                                date(2025, 12, 1), date(2026, 1, 1), date(2026, 2, 1), date(2026, 3, 1)]
    sep = by_month[date(2025, 9, 1)]
    assert (round(sep["ratio_prior_year"], 2), round(sep["ratio"], 2)) == (0.61, 0.22)
    assert (round(sep["peer_ratio_prior_year"], 2), round(sep["peer_ratio"], 2)) == (0.56, 0.54)
    assert (sep["scans"], sep["sellin_packs"]) == (62_402, 288_970)
    for m in (7, 8, 9, 10):
        alone = run(con, month(2025, m), filters={"sub_region": ["BR-South"]})[0]  # the same month asked on its own
        for k in ("scans", "sellin_packs", "ratio", "ratio_prior_year", "peer_ratio", "peer_ratio_prior_year"):
            assert by_month[date(2025, m, 1)][k] == pytest.approx(alone[k]), (m, k)


def test_month_split_sums_equal_the_single_window_for_the_same_dates(con):
    f = {"sub_region": ["BR-South"]}
    rows = run(con, JUL25_MAR26, group_by=["month"], filters=f)
    whole = run(con, JUL25_MAR26, filters=f)[0]
    assert sum(r["scans"] for r in rows) == whole["scans"] and sum(r["sellin_packs"] for r in rows) == whole["sellin_packs"]


def test_a_month_split_has_no_rank_but_the_same_months_without_a_split_do(con):
    split = run(con, JUL25_MAR26, group_by=["sub_region", "month"], filters={"sub_region": ["BR-South"]})
    assert split and all(r["sub_region_rank"] is None and r["lead_over_next_pts"] is None for r in split)
    plain = run(con, JUL25_MAR26, filters={"sub_region": ["BR-South"]})[0]
    assert plain["sub_region_rank"] is not None


def test_partial_first_and_last_months_are_clipped_to_the_asked_dates(con):
    rows = run(con, (date(2025, 9, 15), date(2025, 10, 10)), group_by=["month"], filters={"sub_region": ["BR-South"]})
    assert [r["month"] for r in rows] == [date(2025, 9, 1), date(2025, 10, 1)]
    full_sep = run(con, month(2025, 9), filters={"sub_region": ["BR-South"]})[0]
    assert rows[0]["sellin_packs"] < full_sep["sellin_packs"]


def test_a_tm_month_split_still_shows_only_ratios_never_peer_volumes():
    tm = next(u for u in policy.users.values() if u.role == "Territory Manager" and u.territory == "BR-S01")
    query = MetricQuery(metric_id=M, start=JUL25_MAR26[0], end=JUL25_MAR26[1], group_by=["month"], filters={"territory": ["BR-S01"]})
    auth = policy.authorize(tm, query, cat)
    assert auth.allowed
    c = compile_query(query, cat, auth.scope)
    assert c.dims == ["month"] and {m["name"] for m in c.measures} >= {"ratio", "peer_ratio"}
    cols, rows = db.run(db.connect(), c.sql)
    assert set(cols) == {"month", *(m["name"] for m in c.measures)}
    assert not {"ps", "pd", "peer_list", "ps_py", "pd_py"} & set(cols)
    own = dict(zip(cols, rows[2]))  # Sep 2025: the peer ratio is BR-Center's, an aggregate over 4 territories
    assert own["peer_territories"] == 4 and own["peer_ratio"] == pytest.approx(0.54, abs=0.005)


def test_the_month_caveat_is_shown_only_when_split_by_month(tmp_path):
    q1, q2 = "sell-through br-south by month", "sell-through br-south"
    spec = PeriodSpec(type="fiscal_quarter", fiscal_year=2026, quarter=1)
    f = [Filter(dim="sub_region", values=["BR-South"])]
    svc = AnalystService(FakeMapper({q1: MapperOutput(kind="metric", metric_ids=[M], period=spec, group_by=["month"], filters=f),
                                     q2: MapperOutput(kind="metric", metric_ids=[M], period=spec, filters=f)}),
                         catalog=cat, policy=policy, requests_path=tmp_path / "r.jsonl", audit_path=tmp_path / "a.jsonl")
    gsh = next(u.user_id for u in policy.users.values() if u.role == "Global Sales Head")
    split, plain = svc.ask(gsh, q1), svc.ask(gsh, q2)
    assert split.status == plain.status == "answered"
    assert any("Single months are noisy" in c for c in split.caveats)
    assert not any("Single months are noisy" in c for c in plain.caveats)
    assert len(split.results[0].rows) == 3  # Oct, Nov, Dec 2025
