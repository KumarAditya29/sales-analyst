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


NET = "achievement_net_of_later_returns"


def test_net_achievement_brs_fy25_q4_and_fy26_q1(con):  # findings F6: 134% -> 111%, 105% -> 90%
    q4 = run(con, NET, *FY25_Q4, filters={"sub_region": ["BR-South"]})[0]
    q1 = run(con, NET, *FY26_Q1, filters={"sub_region": ["BR-South"]})[0]
    assert (round(q4["achievement_pct"]), round(q4["achievement_net_pct"])) == (134, 111)
    assert (round(q1["achievement_pct"]), round(q1["achievement_net_pct"])) == (105, 90)
    # the BRL millions behind them
    assert [round(q4[k] / 1e6, 1) for k in ("target_local", "sales_local", "later_returns_local")] == [199.3, 267.9, 47.6]
    assert [round(q1[k] / 1e6, 1) for k in ("target_local", "sales_local", "later_returns_local")] == [154.6, 162.1, 22.9]


def test_net_achievement_by_territory(con):  # findings F6 table: (gross, net)
    expected = {
        date(2025, 7, 1): {"BR-S01": (135, 114), "BR-S02": (146, 118), "BR-S03": (135, 108), "BR-S04": (123, 101)},
        date(2025, 10, 1): {"BR-S01": (114, 99), "BR-S02": (106, 85), "BR-S03": (110, 96), "BR-S04": (90, 81)},
    }
    rows = run(con, NET, date(2025, 7, 1), date(2025, 12, 31), group_by=["territory", "quarter"], filters={"sub_region": ["BR-South"]})
    got = {(r["quarter"], r["territory"]): (round(r["achievement_pct"]), round(r["achievement_net_pct"])) for r in rows}
    for q, terrs in expected.items():
        for terr, pair in terrs.items():
            assert got[(q, terr)] == pair, (q, terr)
    assert got[(date(2025, 10, 1), "BR-S04")] == (90, 81)  # the territory at the payout threshold on gross, 81% net


def test_net_achievement_when_nothing_came_back_equals_gross(con):  # findings F6: FY25 Q3 101% -> 101%
    r = run(con, NET, date(2025, 4, 1), date(2025, 6, 30), filters={"sub_region": ["BR-South"]})[0]
    assert round(r["achievement_pct"]) == round(r["achievement_net_pct"]) == 101
    assert round(r["later_returns_local"] / 1e6, 1) == 0.4


def test_net_achievement_gross_side_equals_the_official_target_achievement(con):
    net = {(r["territory"], r["quarter"]): r["achievement_pct"] for r in run(con, NET, date(2024, 10, 1), date(2026, 6, 30), group_by=["territory", "quarter"])}
    off = {(r["territory"], r["quarter"]): r["achievement_pct"] for r in run(con, "target_achievement", date(2024, 10, 1), date(2026, 6, 30), group_by=["territory", "quarter"])}
    assert net.keys() == off.keys() and all(net[k] == pytest.approx(off[k], rel=1e-9) for k in net)


def test_net_achievement_reads_sales_returns_and_targets_and_needs_whole_quarters():
    assert cat.domains(NET) == {"sell_in", "returns", "targets"}
    with pytest.raises(CompileError):
        compile_query(MetricQuery(metric_id=NET, start=date(2025, 8, 1), end=date(2025, 9, 30)), cat, ALL)


AUG31 = date(2026, 8, 31)
LATEST = (date(2024, 7, 1), date(2026, 9, 30))


def test_receivables_outstanding_at_31_aug_2026(con):  # findings H5: about USD 152.7M; F3: Brazil BRL 401.2M, about USD 68.7M
    total = run(con, "receivables_outstanding", *LATEST)[0]
    assert total["as_at"] == AUG31 and total["outstanding_usd"] / 1e6 == pytest.approx(152.7, abs=0.05)
    by_region = {r["region"]: r["outstanding_usd"] / 1e6 for r in run(con, "receivables_outstanding", *LATEST, group_by=["region"])}
    assert by_region["BR"] == pytest.approx(68.7, abs=0.05) and sum(by_region.values()) == pytest.approx(152.7, abs=0.05)


def test_disputed_at_31_aug_2026(con):  # findings H5: 12 distributors (3 BR, 9 IN), USD 0.86M (BR 0.39M, IN 0.48M)
    total = run(con, "disputed", *LATEST)[0]
    assert total["disputing_distributors"] == 12
    assert total["disputed_usd"] / 1e6 == pytest.approx(0.86, abs=0.01)
    by = {r["region"]: r for r in run(con, "disputed", *LATEST, group_by=["region"])}
    assert (by["BR"]["disputing_distributors"], by["IN"]["disputing_distributors"]) == (3, 9)
    assert by["BR"]["disputed_usd"] / 1e6 == pytest.approx(0.39, abs=0.005) and by["IN"]["disputed_usd"] / 1e6 == pytest.approx(0.48, abs=0.005)
    assert by["EU"]["disputing_distributors"] == 0 and by["NA"]["disputing_distributors"] == 0


def test_overdue_buckets_add_up_and_outstanding_is_not_due_plus_overdue(con):  # data-profile section 8: buckets add up on every row
    o = run(con, "overdue", *LATEST)[0]
    assert o["overdue_usd"] == pytest.approx(o["overdue_1_30_usd"] + o["overdue_31_60_usd"] + o["overdue_61_90_usd"] + o["overdue_90_plus_usd"], rel=1e-9)
    r = run(con, "receivables_outstanding", *LATEST)[0]
    assert r["outstanding_usd"] == pytest.approx(r["not_due_usd"] + o["overdue_usd"], rel=1e-9)
    assert 0 < o["overdue_90_plus_usd"] < o["overdue_usd"]


def test_a_balance_uses_one_month_end_and_never_adds_snapshots(con):
    q2 = run(con, "receivables_outstanding", date(2026, 4, 1), date(2026, 6, 30))[0]  # three month ends inside: only 30 Jun counts
    assert q2["as_at"] == date(2026, 6, 30)
    jun = run(con, "receivables_outstanding", date(2026, 6, 1), date(2026, 6, 30))[0]
    assert q2["outstanding_usd"] == jun["outstanding_usd"]
    assert run(con, "receivables_outstanding", date(2026, 9, 1), date(2026, 9, 30))[0]["as_at"] is None  # no September snapshot


def test_receivables_metrics_read_only_the_receivables_domain():
    for m in ("overdue", "receivables_outstanding", "disputed"):
        assert cat.domains(m) == {"receivables"} and cat.metrics[m].point_in_time


def test_pending_credits_at_the_extract_date(con):  # findings H5: 111 pending (IN 97, BR 14), all past 30 days, oldest 180 days, about USD 1.9M
    by = {r["currency"]: r for r in run(con, "credits_pending", *LATEST)}
    assert set(by) == {"BRL", "INR"}
    assert (by["INR"]["pending_credits"], by["BRL"]["pending_credits"]) == (97, 14)
    assert (by["INR"]["past_policy_credits"], by["BRL"]["past_policy_credits"]) == (97, 14)       # every one is past the 30-day policy
    assert (by["INR"]["oldest_age_days"], by["BRL"]["oldest_age_days"]) == (180, 179)
    assert by["INR"]["pending_local"] / 1e6 == pytest.approx(134.1, abs=0.1) and by["BRL"]["pending_local"] / 1e6 == pytest.approx(2.26, abs=0.01)
    assert by["INR"]["pending_usd"] / 1e6 == pytest.approx(1.53, abs=0.01) and by["BRL"]["pending_usd"] / 1e6 == pytest.approx(0.39, abs=0.01)
    assert sum(r["pending_usd"] for r in by.values()) / 1e6 == pytest.approx(1.91, abs=0.01)


def test_every_distributor_withholding_payment_has_a_late_credit_pending(con):  # findings H5: all 12
    disputing = {r["distributor"] for r in run(con, "disputed", *LATEST, group_by=["distributor"]) if r["disputed_usd"] > 0}
    late = {r["distributor"] for r in run(con, "credits_pending", *LATEST, group_by=["distributor"]) if r["past_policy_credits"] > 0}
    assert len(disputing) == 12 and disputing <= late


def test_pending_credits_can_be_listed_credit_by_credit(con):
    rows = run(con, "credits_pending", *LATEST, group_by=["credit", "scheme"], filters={"region": ["BR"]})
    assert len(rows) == 14 and all(r["pending_credits"] == 1 for r in rows) and all(r["currency"] == "BRL" for r in rows)
    assert {r["scheme"] for r in rows}


def test_pending_credits_age_counts_to_the_end_of_the_period(con):
    assert run(con, "credits_pending", *LATEST)[0]["oldest_age_days"] in (179, 180)


def test_finance_return_rate_by_region_fy2026(con):  # findings H7 table: returns / Sales, USD millions
    h7 = {"BR": (12.92, 170.14), "EU": (1.36, 124.07), "IN": (0.68, 88.11), "NA": (1.75, 177.94)}
    got = {r["region"]: r for r in run(con, "return_rate_period", *FY26, group_by=["region"])}
    for region, (ret, sales) in h7.items():
        assert got[region]["returned_usd"] / 1e6 == pytest.approx(ret, abs=0.01), region
        assert got[region]["sales_usd"] / 1e6 == pytest.approx(sales, abs=0.01), region
        assert got[region]["return_rate_pct"] == pytest.approx(100 * ret / sales, abs=0.03), region
    assert round(got["BR"]["return_rate_pct"], 1) == 7.6 and round(got["NA"]["return_rate_pct"], 1) == 1.0


def test_finance_return_rate_agrees_with_the_returns_and_sales_metrics(con):
    rr = run(con, "return_rate_period", *FY26)[0]
    assert rr["returned_usd"] == pytest.approx(run(con, "returns", *FY26)[0]["returned_usd"], rel=1e-9)
    assert rr["sales_usd"] == pytest.approx(sum(r["sales_usd"] for r in run(con, "sales_gross", *FY26)), rel=1e-9)


def test_finance_return_rate_spikes_in_the_quarters_the_stock_came_back(con):  # a return is counted when it happens
    by_q = {r["quarter"]: r["return_rate_pct"] for r in run(con, "return_rate_period", date(2025, 7, 1), date(2026, 6, 30), group_by=["quarter"],
                                                          filters={"sub_region": ["BR-South"]})}
    assert by_q[date(2026, 1, 1)] > 4 * by_q[date(2025, 7, 1)] and by_q[date(2026, 4, 1)] > by_q[date(2025, 10, 1)]


def test_credit_issue_time_by_region(con):  # findings H5 table (issued credits, all accrual dates)
    h5 = {  # region: (issued, median, p90, % within 30, % over 120)
        "NA": (340, 33, 43, 40.6, 0.0), "EU": (516, 33, 43, 43.4, 0.0), "BR": (700, 34, 45, 37.0, 6.3), "IN": (1083, 77, 142, 0.0, 12.4),
    }
    got = {r["region"]: r for r in run(con, "credit_issue_days", *LATEST, group_by=["region"])}
    for region, (n, med, p90, within, over) in h5.items():
        r = got[region]
        assert (r["credits_issued"], round(r["median_days"]), round(r["p90_days"])) == (n, med, p90), region
        assert round(r["pct_within_30_days"], 1) == within and round(r["pct_over_120_days"], 1) == over, region
    assert got["IN"]["longest_days"] == 238 and got["BR"]["longest_days"] == 238


def test_credit_issue_time_overall(con):  # findings H5: 2,639 issued, 23.5% within 30 days, median 41, 6.7% over 120, max 238
    a = run(con, "credit_issue_days", *LATEST)[0]
    assert a["credits_issued"] == 2639 and round(a["median_days"]) == 41
    assert round(a["pct_within_30_days"], 1) == 23.5 and round(a["pct_over_120_days"], 1) == 6.7 and a["longest_days"] == 238


def test_credit_issue_time_in_the_distributors_own_territory(con):  # findings H5: BR-S01 maximum 45 days over 84 credits
    r = run(con, "credit_issue_days", *LATEST, filters={"territory": ["BR-S01"]})[0]
    assert r["credits_issued"] == 84 and r["longest_days"] == 45


def test_credit_issue_time_only_counts_issued_credits(con):
    n = con.execute("select count(*) from schemes_and_credits where status = 'Issued'").fetchone()[0]
    assert run(con, "credit_issue_days", *LATEST)[0]["credits_issued"] == n
    assert cat.domains("credit_issue_days") == {"schemes_credits"} and not cat.metrics["credit_issue_days"].amounts


SEASON = "return_rate_season"


def test_season_windows_are_pinned_to_the_regions_table(con):
    """The windows are hard-coded (decision G1). If the text in regions.main_sell_in_months changes, this fails."""
    import re
    mon = {m: i for i, m in enumerate("Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(), 1)}
    expected = set()
    for region, text in con.execute("select region_code, main_sell_in_months from regions").fetchall():
        for part in text.split(" and "):
            m = re.search(r"([A-Z][a-z]{2}) to ([A-Z][a-z]{2})", part)  # the first range of each part: Brazil's "smaller peak" is not a season
            expected.add((region, mon[m.group(1)], mon[m.group(2)]))
    got = set(con.execute(cat.with_clause(["season_windows"]) + "\nselect region, m_from, m_to from season_windows").fetchall())
    assert got == expected and len(got) == 6


def test_season_return_rate_brs_2025_from_the_h3_order_month_table(con):  # findings H3: Jul to Oct 2025 orders and their returns
    rows = {r["season"]: r for r in run(con, SEASON, date(2025, 7, 1), date(2025, 10, 31), group_by=["season"], filters={"sub_region": ["BR-South"]})}
    assert set(rows) == {"BR Jul-Oct 2025"}
    r = rows["BR Jul-Oct 2025"]
    assert r["ordered_packs"] == 109_377 + 284_349 + 288_970 + 228_412 == 911_108
    assert r["returned_packs"] == 8_469 + 58_430 + 59_699 + 40_392 == 166_990
    assert round(r["return_rate_pct"], 2) == 18.33 and r["outside_season_packs"] is None


def test_season_return_rate_brs_a_year_earlier_was_about_a_percent(con):  # findings H3/H4: the prior season's Jul to Sep orders returned about 0.8%
    r = run(con, SEASON, date(2024, 7, 1), date(2024, 9, 30), filters={"sub_region": ["BR-South"]})[0]
    assert round(r["return_rate_pct"], 1) == 0.8


def test_season_return_rate_by_month_matches_the_h3_table(con):  # findings H3: 7.7, 20.5, 20.7, 17.7% by order month
    expected = {(2025, 7): (109_377, 8_469), (2025, 8): (284_349, 58_430), (2025, 9): (288_970, 59_699), (2025, 10): (228_412, 40_392)}
    for (y, m), (ordered, returned) in expected.items():
        import calendar
        r = run(con, SEASON, date(y, m, 1), date(y, m, calendar.monthrange(y, m)[1]), filters={"sub_region": ["BR-South"]})[0]
        assert (r["ordered_packs"], r["returned_packs"]) == (ordered, returned)
    assert [round(100 * r / o, 1) for o, r in expected.values()] == [7.7, 20.5, 20.7, 17.7]


def test_orders_outside_every_season_are_reported_not_hidden(con):
    r = run(con, SEASON, date(2026, 1, 1), date(2026, 2, 28), filters={"sub_region": ["BR-South"]})[0]  # Brazil's smaller Jan-Feb peak is not a season
    assert r["ordered_packs"] is None and r["return_rate_pct"] is None and r["outside_season_packs"] == 133_404 + 95_438
    # in-season + outside = every pack sold in the period, for every region
    for region in ("BR", "NA", "EU", "IN"):
        s = run(con, SEASON, *FY26, filters={"region": [region]})[0]
        packs = run(con, "sales_packs", *FY26, filters={"region": [region]})[0]["packs"]
        assert (s["ordered_packs"] or 0) + (s["outside_season_packs"] or 0) == packs, region
        assert 0 < s["ordered_packs"] < packs


def test_seasons_are_labelled_and_numbered_per_region(con):
    labels = {r["season"] for r in run(con, SEASON, *FY26, group_by=["season"]) if r["season"]}
    # FY2026 starts with October 2025 orders, which belong to the Brazil season that began in July 2025
    assert labels == {"BR Jul-Oct 2025", "BR Jul-Oct 2026", "NA Dec-Apr 2025/26", "EU Aug-Oct 2025", "EU Feb-Apr 2026", "EU Aug-Oct 2026",
                      "IN Oct-Nov 2025", "IN May-Jul 2026"}
    # an NA order in January 2026 belongs to the season that started in December 2025
    na = {r["season"]: r for r in run(con, SEASON, date(2026, 1, 1), date(2026, 1, 31), group_by=["season"], filters={"region": ["NA"]})}
    assert set(na) == {"NA Dec-Apr 2025/26"}


def test_season_rate_counts_returns_against_the_order_not_the_return_date(con):
    # BR-South's stock ordered in Aug 2025 mostly came back in Feb to Apr 2026: the season rate is high while the quarter of the orders is quiet
    season = run(con, SEASON, date(2025, 7, 1), date(2025, 10, 31), filters={"sub_region": ["BR-South"]})[0]["return_rate_pct"]
    finance = run(con, "return_rate_period", date(2025, 7, 1), date(2025, 10, 31), filters={"sub_region": ["BR-South"]})[0]["return_rate_pct"]
    assert season > 10 * finance


def test_season_return_rate_reads_sell_in_and_returns_and_pairs_with_finance():
    assert cat.domains(SEASON) == {"sell_in", "returns"} and not cat.metrics[SEASON].amounts
    assert cat.metrics[SEASON].pair_with == "return_rate_period" and cat.metrics["return_rate_period"].pair_with == SEASON


def test_a_period_that_cuts_a_season_rates_only_the_part_inside_it(con):
    whole = {r["season"]: r for r in run(con, SEASON, date(2025, 7, 1), date(2025, 10, 31), group_by=["season"], filters={"region": ["BR"]})}["BR Jul-Oct 2025"]
    cut = {r["season"]: r for r in run(con, SEASON, *FY26, group_by=["season"], filters={"region": ["BR"]})}["BR Jul-Oct 2025"]
    assert cut["ordered_packs"] < whole["ordered_packs"] and cut["return_rate_pct"] != whole["return_rate_pct"]
    assert any("cuts a season" in c for c in cat.metrics[SEASON].caveats)


def test_nothing_a_user_reads_points_at_the_repo_notes():
    """Definitions, owners and caveats are shown on the answer card, so they must not cite notes/, findings or assumption ids."""
    from app.semantic.catalog import load_catalog
    import re
    for m in load_catalog().metrics.values():
        texts = [m.owner, m.definition, m.formula, m.date_basis, m.currency_rule, m.deprecated_note or "", *m.caveats,
                 *(c for cs in m.caveats_by_dim.values() for c in cs)]
        for t in texts:
            assert not re.search(r"notes/|findings|assumptions\.md|research\.md|\bassumption [A-Z]\d|\b[HFG]\d{1,2}\)", t), (m.id, t[:120])
