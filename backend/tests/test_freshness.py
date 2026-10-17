from datetime import date

import pytest

from app import db
from app.access.permissions import AccessPolicy
from app.freshness import TABLE_TEXT, cut_to, expected_through, freshness_for, tables_for
from app.semantic.catalog import load_catalog

cat = load_catalog()
policy = AccessPolicy.from_warehouse()
ALL_REGIONS = {"NA", "BR", "EU", "IN"}
SEP30, JUN30 = date(2026, 9, 30), date(2026, 6, 30)


@pytest.fixture(scope="module")
def con():
    return db.connect()


def get(entries, table, region):
    return next(e for e in entries if e.table == table and e.region == region)


def test_brazil_sales_are_stale_and_the_numbers_match_the_findings(con):  # findings H6
    e = get(freshness_for(con, ["sell_in_orders"], ALL_REGIONS, SEP30), "sell_in_orders", "BR")
    assert e.status == "stale" and e.data_through == date(2026, 9, 21)
    assert e.days_behind == 9
    assert e.non_success_loads == 37 and e.non_success_since_last_success == 2 and e.latest_failure == SEP30
    assert e.affects_answer
    assert "Brazil sales are loaded through 21 Sep 2026" in e.warning and "9 days behind" in e.warning
    assert "37 loads failed or were skipped" in e.warning


def test_other_regions_are_fresh(con):
    entries = freshness_for(con, ["sell_in_orders", "returns", "schemes_and_credits", "dealer_scans"], ALL_REGIONS, SEP30)
    for e in entries:
        if e.region != "BR":
            assert e.status == "ok" and e.data_through == date(2026, 9, 29) and not e.affects_answer and e.warning is None


def test_brazil_has_149_non_success_loads_across_its_five_tables(con):  # findings H6: 149
    tables = ["sell_in_orders", "returns", "schemes_and_credits", "dealer_scans", "receivables_aging"]
    br = [e for e in freshness_for(con, tables, {"BR"}, SEP30)]
    assert sum(e.non_success_loads for e in br) == 149


def test_brazil_august_receivables_are_unverified(con):  # findings F3
    entries = freshness_for(con, ["receivables_aging"], ALL_REGIONS, date(2026, 8, 31))
    br = get(entries, "receivables_aging", "BR")
    assert br.status == "unverified" and br.data_through == date(2026, 7, 31) and br.rows_after_verified == date(2026, 8, 31)
    assert br.affects_answer
    assert "no successful Brazil receivables load after 31 Jul 2026 (the 9 Sep 2026 load: Failed: schema mismatch on source view)" in br.warning
    for r in ("EU", "IN", "NA"):
        assert get(entries, "receivables_aging", r).status == "ok"


def test_brazil_receivables_are_the_only_unverified_data_in_the_warehouse(con):
    tables = ["sell_in_orders", "returns", "schemes_and_credits", "dealer_scans", "receivables_aging"]
    odd = [(e.table, e.region) for e in freshness_for(con, tables, ALL_REGIONS, SEP30) if e.status == "unverified"]
    assert odd == [("receivables_aging", "BR")]


def test_stale_data_does_not_matter_for_a_period_it_fully_covers(con):
    e = get(freshness_for(con, ["sell_in_orders"], {"BR"}, JUN30), "sell_in_orders", "BR")
    assert e.status == "stale" and not e.affects_answer and e.warning  # still described, but not a blocker
    assert cut_to([e]) == {}


def test_period_is_cut_to_where_brazil_data_ends(con):
    entries = freshness_for(con, ["sell_in_orders", "returns", "schemes_and_credits"], ALL_REGIONS, SEP30)
    assert cut_to(entries) == {"BR": date(2026, 9, 21)}
    assert cut_to(freshness_for(con, ["sell_in_orders"], {"NA", "EU", "IN"}, SEP30)) == {}


def test_receivables_expect_the_last_month_end_whose_load_has_run():
    assert expected_through("receivables_aging", date(2026, 9, 30)) == date(2026, 8, 31)
    assert expected_through("receivables_aging", date(2026, 10, 3)) == date(2026, 8, 31)  # Sep snapshot loads on the 9th
    assert expected_through("receivables_aging", date(2026, 10, 9)) == date(2026, 9, 30)
    assert expected_through("sell_in_orders", date(2026, 9, 30)) == date(2026, 9, 28)


def test_global_feeds_are_reported_once_under_global(con):
    entries = freshness_for(con, ["fx_rates", "weather_weekly"], ALL_REGIONS, SEP30)
    assert [(e.table, e.region, e.status) for e in entries] == [("fx_rates", "GLOBAL", "ok"), ("weather_weekly", "GLOBAL", "ok")]


def test_tables_come_from_the_metrics_cleaning_layer():
    assert tables_for(cat, ["sales_gross"]) == ["fx_rates", "sell_in_orders"]
    assert tables_for(cat, ["net_sales"]) == ["fx_rates", "returns", "schemes_and_credits", "sell_in_orders"]
    assert set(tables_for(cat, list(cat.metrics))) <= set(TABLE_TEXT)


def user_of(role, **attrs):
    return next(u for u in policy.users.values() if u.role == role and all(getattr(u, k) == v for k, v in attrs.items()))


def test_only_the_regions_a_question_reaches_count():
    tm_brs = user_of("Territory Manager", territory="BR-S01")
    tm_na = user_of("Territory Manager", region="NA")
    head = user_of("Global Sales Head")
    assert policy.regions(tm_brs, ["sell_in"], {}) == {"BR"}
    assert policy.regions(tm_na, ["sell_in"], {}) == {"NA"}
    assert policy.regions(head, ["sell_in"], {}) == ALL_REGIONS
    assert policy.regions(head, ["sell_in"], {"region": ["IN"]}) == {"IN"}
    assert policy.regions(head, ["sell_in"], {"sub_region": ["BR-South"]}) == {"BR"}
    assert policy.regions(user_of("Regional Sales Manager", sub_region="EU"), ["sell_in"], {}) == {"EU"}
    kam = next(u for u in policy.users.values() if u.role == "Key Account Manager" and u.region == "NA")
    assert policy.regions(kam, ["sell_in"], {}) == {"NA"}


def test_an_india_user_gets_no_brazil_warning(con):
    head = user_of("Global Sales Head")
    regions = policy.regions(head, ["sell_in"], {"region": ["IN"]})
    entries = freshness_for(con, ["sell_in_orders"], regions, SEP30)
    assert [e.region for e in entries] == ["IN"] and cut_to(entries) == {}


def test_summary_merges_tables_with_the_same_cause_into_one_message(con):
    from app.freshness import summarize
    entries = [e for e in freshness_for(con, ["sell_in_orders", "returns", "schemes_and_credits", "dealer_scans"], ALL_REGIONS, SEP30) if e.affects_answer]
    msgs = summarize(entries)
    assert len(msgs) == 1
    assert msgs[0].startswith("Brazil sales, returns, scheme credits and dealer scans are loaded through 21 Sep 2026")
    receivables = [e for e in freshness_for(con, ["receivables_aging"], {"BR"}, SEP30) if e.affects_answer]
    assert summarize(receivables) == [receivables[0].warning]
    assert summarize([]) == []


def test_unverified_rows_are_warned_about_but_the_period_is_not_cut_to_a_date(con):
    entries = freshness_for(con, ["receivables_aging"], {"BR"}, date(2026, 9, 30))
    assert entries[0].status == "unverified" and entries[0].affects_answer
    assert cut_to(entries) == {}


def test_a_single_stale_table_reads_naturally(con):
    from app.freshness import summarize
    e = [x for x in freshness_for(con, ["schemes_and_credits"], {"BR"}, SEP30)]
    assert summarize(e)[0].startswith("Brazil scheme credits are loaded through 21 Sep 2026, 9 days behind")
