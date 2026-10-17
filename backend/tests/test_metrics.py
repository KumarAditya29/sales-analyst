from datetime import date

import pytest

from app import db
from app.semantic.catalog import load_catalog
from app.semantic.compiler import CompileError, MetricQuery, compile_query, quarter_aligned

cat = load_catalog()
ALL = {d: "true" for d in ("sell_in", "returns", "targets", "dealer_scans", "receivables", "schemes_credits")}


@pytest.fixture(scope="module")
def con():
    return db.connect()


def run(con, metric_id, start, end, group_by=(), filters=None, scope=None):
    c = compile_query(
        MetricQuery(metric_id=metric_id, start=start, end=end, group_by=list(group_by), filters=filters or {}),
        cat, scope or ALL,
    )
    cur = con.execute(c.sql)
    cols = [d[0] for d in cur.description]
    return [dict(zip(cols, r)) for r in cur.fetchall()]


FY25_Q4 = (date(2025, 7, 1), date(2025, 9, 30))
FY26_Q1 = (date(2025, 10, 1), date(2025, 12, 31))
FY26 = (date(2025, 10, 1), date(2026, 9, 30))


def test_sales_gross_brs_fy25_q4_in_brl(con):  # findings F4: BRL 267.9M
    rows = run(con, "sales_gross", *FY25_Q4, filters={"sub_region": ["BR-South"]})
    assert len(rows) == 1 and rows[0]["currency"] == "BRL"
    assert rows[0]["sales_local"] / 1e6 == pytest.approx(267.9, abs=0.05)


def test_sales_gross_never_sums_currencies(con):
    rows = run(con, "sales_gross", *FY26)
    assert {r["currency"] for r in rows} == {"USD", "CAD", "EUR", "GBP", "BRL", "INR"}
    usd_total = sum(r["sales_usd"] for r in rows) / 1e6
    assert usd_total == pytest.approx(560.3, abs=0.05)  # findings H7


def test_net_sales_fy2026_by_region(con):  # findings H7 table
    rows = {r["region"]: r["net_sales_usd"] / 1e6 for r in run(con, "net_sales", *FY26, group_by=["region"])}
    assert rows["BR"] == pytest.approx(146.48, abs=0.05)
    assert rows["EU"] == pytest.approx(115.33, abs=0.05)
    assert rows["IN"] == pytest.approx(81.69, abs=0.05)
    assert rows["NA"] == pytest.approx(164.89, abs=0.05)
    assert sum(rows.values()) == pytest.approx(508.4, abs=0.1)


def test_net_sales_bridge_components(con):
    rows = {r["component"]: r["net_sales_usd"] / 1e6 for r in run(con, "net_sales", *FY26, group_by=["component"], filters={"region": ["BR"]})}
    assert rows["gross_invoiced"] == pytest.approx(173.60, abs=0.05)
    assert rows["returns"] == pytest.approx(-12.92, abs=0.05)
    assert rows["scheme_credits"] == pytest.approx(-14.09, abs=0.05)
    assert rows["negative_invoice_lines"] == pytest.approx(-0.10, abs=0.05)


def test_target_achievement_brs(con):  # findings F4: 134% and 105%
    q4 = run(con, "target_achievement", *FY25_Q4, filters={"sub_region": ["BR-South"]})
    q1 = run(con, "target_achievement", *FY26_Q1, filters={"sub_region": ["BR-South"]})
    assert round(q4[0]["achievement_pct"]) == 134
    assert round(q1[0]["achievement_pct"]) == 105


def test_target_achievement_join_loses_no_sales(con):
    rows = run(con, "target_achievement", date(2024, 10, 1), date(2026, 6, 30))
    achieved = sum(r["sales_local"] for r in rows if r["currency"] == "BRL")
    direct = run(con, "sales_gross", date(2024, 10, 1), date(2026, 6, 30), filters={"currency": ["BRL"]})[0]["sales_local"]
    assert achieved == pytest.approx(direct, rel=1e-9)


def test_target_achievement_requires_whole_quarters():
    with pytest.raises(CompileError) as e:
        compile_query(MetricQuery(metric_id="target_achievement", start=date(2025, 8, 1), end=date(2025, 9, 30)), cat, ALL)
    assert e.value.code == "period_not_quarter_aligned"
    assert quarter_aligned(*FY25_Q4) and quarter_aligned(date(2025, 7, 1), date(2026, 6, 30))
    assert not quarter_aligned(date(2025, 7, 2), date(2025, 9, 30))


def test_scope_predicate_is_in_the_sql_and_filters_rows(con):
    scope = {**ALL, "sell_in": "terr = 'BR-S01'"}
    c = compile_query(MetricQuery(metric_id="sales_gross", start=FY26[0], end=FY26[1], group_by=["territory"]), cat, scope)
    assert "terr = 'BR-S01'" in c.sql
    cur = con.execute(c.sql)
    cols = [d[0] for d in cur.description]
    assert {r[cols.index("territory")] for r in cur.fetchall()} == {"BR-S01"}


def test_missing_scope_domain_fails_closed():
    with pytest.raises(CompileError) as e:
        compile_query(MetricQuery(metric_id="net_sales", start=FY26[0], end=FY26[1]), cat, {"sell_in": "true"})
    assert e.value.code == "no_scope"


def test_domains_are_derived_from_ctes():
    assert cat.domains("sales_gross") == {"sell_in"}
    assert cat.domains("net_sales") == {"sell_in", "returns", "schemes_credits"}
    assert cat.domains("target_achievement") == {"sell_in", "targets"}


def test_rejects_bad_dims_and_filter_values():
    with pytest.raises(CompileError) as e:
        compile_query(MetricQuery(metric_id="sales_gross", start=FY26[0], end=FY26[1], group_by=["component"]), cat, ALL)
    assert e.value.code == "dim_not_allowed"
    with pytest.raises(CompileError) as e:
        compile_query(MetricQuery(metric_id="sales_gross", start=FY26[0], end=FY26[1], filters={"region": ["BR') or ('1'='1"]}), cat, ALL)
    assert e.value.code == "bad_filter_value"


def test_sales_packs_brs_aug_sep(con):  # findings H3: packs ordered, BR-South
    by_month = {r["month"]: r["packs"] for r in run(con, "sales_packs", date(2024, 8, 1), date(2025, 9, 30), group_by=["month"],
                                                      filters={"sub_region": ["BR-South"]})}
    assert by_month[date(2025, 8, 1)] == 284_349 and by_month[date(2025, 9, 1)] == 288_970
    assert by_month[date(2024, 8, 1)] == 188_209 and by_month[date(2024, 9, 1)] == 186_469


def test_sales_packs_matches_the_lines_behind_sales_gross(con):
    packs = run(con, "sales_packs", *FY26)[0]["packs"]
    raw = con.execute("select sum(quantity) from (select distinct * from sell_in_orders) where quantity > 0 "
                      "and order_date between date '2025-10-01' and date '2026-09-30'").fetchone()[0]
    assert packs == raw


def test_sales_packs_needs_no_fx_and_reads_only_sell_in():
    assert cat.domains("sales_packs") == {"sell_in"}
    sql = compile_query(MetricQuery(metric_id="sales_packs", start=FY26[0], end=FY26[1]), cat, ALL).sql
    assert "fxm" not in sql


FEB_APR_26 = (date(2026, 2, 1), date(2026, 4, 30))


def test_returns_brs_feb_to_apr_2026(con):  # findings H3: 181,626 packs, about USD 11.8M, 93.0% unsold or overstock
    total = run(con, "returns", *FEB_APR_26, filters={"sub_region": ["BR-South"]})[0]
    assert total["returned_packs"] == 181_626
    assert total["returned_usd"] / 1e6 == pytest.approx(11.82, abs=0.02)
    by_month = {r["month"]: r for r in run(con, "returns", *FEB_APR_26, group_by=["month"], filters={"sub_region": ["BR-South"]})}
    assert [by_month[date(2026, m, 1)]["return_lines"] for m in (2, 3, 4)] == [69, 92, 86]
    assert [round(by_month[date(2026, m, 1)]["returned_usd"] / 1e6, 2) for m in (2, 3, 4)] == [3.67, 4.31, 3.84]


def test_returns_by_reason_brs(con):  # findings H3
    by_reason = {r["reason"]: r["returned_packs"] for r in run(con, "returns", *FEB_APR_26, group_by=["reason"], filters={"sub_region": ["BR-South"]})}
    assert by_reason == {"Unsold stock end of season": 104_933, "Overstock": 63_981, "Quality complaint": 10_685, "Near expiry": 2_027}
    unsold_or_over = (by_reason["Unsold stock end of season"] + by_reason["Overstock"]) / sum(by_reason.values())
    assert round(100 * unsold_or_over, 1) == 93.0


def test_returns_drops_the_exact_duplicate_rows(con):
    raw = con.execute("select count(*), sum(quantity) from returns where return_date between date '2025-10-01' and date '2026-09-30'").fetchone()
    clean = run(con, "returns", *FY26)[0]
    assert clean["return_lines"] <= raw[0] and clean["return_lines"] == con.execute(
        "select count(*) from (select distinct * from returns) where return_date between date '2025-10-01' and date '2026-09-30'").fetchone()[0]


def test_returns_reads_only_the_returns_domain():
    assert cat.domains("returns") == {"returns"}
