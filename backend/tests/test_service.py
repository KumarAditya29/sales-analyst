from datetime import date

import pytest

from app.mapper.fake import FakeMapper
from app.mapper.gemini import MapperError
from app.mapper.schema import Filter, MapperOutput
from app.requests_log import list_requests
from app.semantic.periods import PeriodSpec
from app.service import AnalystService, TOTAL_LABEL

FY26 = PeriodSpec(type="fiscal_year", fiscal_year=2026)
Q4_25 = PeriodSpec(type="fiscal_quarter", fiscal_year=2025, quarter=4)


@pytest.fixture(scope="module")
def shared():
    from app.access.permissions import AccessPolicy
    from app.mapper.known_values import load_known_values
    from app.semantic.catalog import load_catalog
    return load_catalog(), AccessPolicy.from_warehouse(), load_known_values()


def make(shared, tmp_path, canned):
    cat, policy, known = shared
    svc = AnalystService(FakeMapper(canned), catalog=cat, policy=policy, known=known,
                         requests_path=tmp_path / "r.jsonl", audit_path=tmp_path / "a.jsonl")
    return svc


def uid(svc, role, **attrs):
    return next(u.user_id for u in svc.policy.users.values() if u.role == role and all(getattr(u, k) == v for k, v in attrs.items()))


def metric(ids, period, **kw):
    return MapperOutput(kind="metric", metric_ids=ids, period=period, **kw)


def test_cdo_bare_sales_shows_both_definitions_with_currency_rows_total_and_gap(shared, tmp_path):
    q = "what were sales in FY26"
    svc = make(shared, tmp_path, {q: metric(["sales_gross"], FY26, bare_concept=True)})
    a = svc.ask(uid(svc, "Chief Digital Officer"), q)
    assert a.status == "answered"
    assert [d.id for d in a.definitions] == ["sales_gross", "net_sales"]
    assert {d.owner for d in a.definitions} == {"Sales Operations", "Finance"}
    sales, net = a.results
    ccy = [r["currency"] for r in sales.rows]
    assert set(ccy) == {"USD", "CAD", "EUR", "GBP", "BRL", "INR", TOTAL_LABEL} and ccy[-1] == TOTAL_LABEL
    total = next(r for r in sales.rows if r["row_type"] == "total")
    assert total["sales_usd"] / 1e6 == pytest.approx(560.3, abs=0.05) and total["sales_local"] is None
    assert net.rows[0]["net_sales_usd"] / 1e6 == pytest.approx(508.4, abs=0.1)
    assert "converted to USD, for comparison only" in a.sentence and "Net sales is USD" in a.sentence
    assert a.period.label == "FY2026" and a.period.cut_to == {"BR": date(2026, 9, 21)}
    assert len(a.warnings) == 1  # one message for Brazil, not one per table
    assert a.warnings[0].startswith("Brazil sales, returns and scheme credits are loaded through 21 Sep 2026, 9 days behind")
    assert "37 loads failed or were skipped" in a.warnings[0]
    assert "Brazil data runs only to 21 Sep 2026" in a.sentence
    assert len(a.sql) == 2 and all("limit" in s.sql.lower() for s in a.sql)
    assert a.filters.scope == ["all data (global)"]


def test_explicit_net_sales_is_not_paired(shared, tmp_path):
    q = "net sales FY26"
    svc = make(shared, tmp_path, {q: metric(["net_sales"], FY26)})
    a = svc.ask(uid(svc, "Global Sales Head"), q)
    assert [r.metric_id for r in a.results] == ["net_sales"]


def test_partner_that_cannot_be_split_is_dropped_with_a_caveat(shared, tmp_path):
    q = "sales by currency"
    svc = make(shared, tmp_path, {q: metric(["sales_gross"], FY26, bare_concept=True, group_by=["currency"])})
    a = svc.ask(uid(svc, "Global Sales Head"), q)
    assert [r.metric_id for r in a.results] == ["sales_gross"]
    assert any("Net sales (Finance)" in c and "cannot be split by currency" in c for c in a.caveats)


def test_tm_gets_own_territory_only_and_no_warning_for_a_fully_loaded_period(shared, tmp_path):
    q = "how did I do against target in FY25 Q4"
    svc = make(shared, tmp_path, {q: metric(["target_achievement"], Q4_25)})
    a = svc.ask(uid(svc, "Territory Manager", territory="BR-S01"), q)
    assert a.status == "answered" and round(a.results[0].rows[0]["achievement_pct"]) == 135  # findings F6: BR-S01 135%
    assert a.filters.scope == ["your territory (BR-S01)"]
    assert "terr = 'BR-S01'" in a.sql[0].sql
    assert a.warnings == [] and a.period.cut_to == {}
    assert any("Brazil" in n for n in a.notes)  # Brazil is stale, but not for this period


def test_tm_asking_for_the_whole_sub_region_is_denied_with_a_reason_and_logged(shared, tmp_path):
    q = "how did BR-S do against target in FY25 Q4"
    svc = make(shared, tmp_path, {q: metric(["target_achievement"], Q4_25, filters=[Filter(dim="sub_region", values=["BR-South"])])})
    a = svc.ask(uid(svc, "Territory Manager", territory="BR-S01"), q)
    assert a.status == "denied" and "your territory (BR-S01)" in a.sentence and a.results == []
    assert a.request_id == "R-0001"
    row = list_requests(tmp_path / "r.jsonl")[0]
    assert row["reason"] == "denied" and row["detail"]["code"] == "out_of_scope" and row["role"] == "Territory Manager"


def test_india_rm_asking_about_brazil_is_refused(shared, tmp_path):
    q = "brazil sales"
    svc = make(shared, tmp_path, {q: metric(["sales_gross"], FY26, filters=[Filter(dim="region", values=["BR"])])})
    a = svc.ask(uid(svc, "Regional Sales Manager", region="IN", sub_region="IN-West-South"), q)
    assert a.status == "denied" and "your sub-region (IN-West-South)" in a.sentence
    assert "That question is about region BR, which is outside it." in a.sentence
    assert a.sql == [] and a.results == []


def test_undefined_metric_is_declined_and_logged_for_the_data_team(shared, tmp_path):
    svc = make(shared, tmp_path, {})
    a = svc.ask(uid(svc, "Global Sales Head"), "what was our gross margin")
    assert a.status == "declined" and "gross margin" in a.sentence and a.request_id == "R-0001"
    assert list_requests(tmp_path / "r.jsonl")[0]["reason"] == "undefined_metric"


def test_clarifications_are_not_logged(shared, tmp_path):
    q = "sales"
    svc = make(shared, tmp_path, {q: MapperOutput(kind="metric", metric_ids=["sales_gross"])})  # no period
    a = svc.ask(uid(svc, "Global Sales Head"), q)
    assert a.status == "clarify" and "period" in a.sentence and a.request_id is None
    assert list_requests(tmp_path / "r.jsonl") == []


def test_achievement_for_part_of_a_quarter_asks_for_a_whole_quarter(shared, tmp_path):
    q = "target in august"
    svc = make(shared, tmp_path, {q: metric(["target_achievement"], PeriodSpec(type="month", year=2026, month=8))})
    a = svc.ask(uid(svc, "Global Sales Head"), q)
    assert a.status == "clarify" and "whole fiscal quarters" in a.sentence


def test_mapper_failures(shared, tmp_path):
    svc = make(shared, tmp_path, {"a": MapperError("boom"), "b": MapperError("quota", code="mapper_rate_limited")})
    u = uid(svc, "Global Sales Head")
    a = svc.ask(u, "a")
    assert a.status == "error" and a.request_id == "R-0001"
    b = svc.ask(u, "b")
    assert b.status == "error" and "quota" in b.sentence and b.request_id is None  # not a data-team matter


def test_every_ask_is_audited(shared, tmp_path):
    q = "net sales FY26"
    svc = make(shared, tmp_path, {q: metric(["net_sales"], FY26)})
    svc.ask(uid(svc, "Global Sales Head"), q)
    svc.ask(uid(svc, "BI Analyst"), q)
    rows = [__import__("json").loads(x) for x in (tmp_path / "a.jsonl").read_text().splitlines()]
    assert [r["status"] for r in rows] == ["answered", "denied"] and rows[0]["metric_ids"] == ["net_sales"]


def test_denied_roles_never_reach_sql(shared, tmp_path):
    q = "sales fy26"
    svc = make(shared, tmp_path, {q: metric(["sales_gross"], FY26)})
    for role in ("Field Agronomist", "Loyalty Program Manager", "BI Analyst"):
        a = svc.ask(uid(svc, role), q)
        assert a.status == "denied" and a.sql == [], role


def test_brazil_receivables_answer_carries_the_unverified_warning_and_no_period_is_needed(shared, tmp_path):
    q = "what is overdue for me"
    svc = make(shared, tmp_path, {q: MapperOutput(kind="metric", metric_ids=["overdue"])})
    a = svc.ask(uid(svc, "Territory Manager", territory="BR-S01"), q)
    assert a.status == "answered" and a.period.label == "latest available" and a.period.cut_to == {}
    assert a.sentence.startswith("Overdue receivables at 31 Aug 2026: USD ") and "90+ days past due (critical)" in a.sentence
    assert len(a.warnings) == 1 and "Brazil receivables for 31 Aug 2026 are in the warehouse" in a.warnings[0] and "unverified" in a.warnings[0]
    assert a.filters.scope == ["your territory (BR-S01)"]


def test_india_receivables_answer_has_no_warning(shared, tmp_path):
    q = "what is outstanding"
    svc = make(shared, tmp_path, {q: MapperOutput(kind="metric", metric_ids=["receivables_outstanding"])})
    a = svc.ask(uid(svc, "Regional Sales Manager", sub_region="IN-West-South"), q)
    assert a.status == "answered" and a.warnings == [] and a.sentence.startswith("Receivables outstanding at 31 Aug 2026: USD ")


def test_receivables_are_refused_to_roles_without_that_domain(shared, tmp_path):
    q = "what is overdue"
    svc = make(shared, tmp_path, {q: MapperOutput(kind="metric", metric_ids=["overdue"])})
    for role in ("Chief Digital Officer", "Sales Operations Analyst", "Field Agronomist"):
        a = svc.ask(uid(svc, role), q)
        assert a.status == "denied" and "no access to receivables" in a.sentence and a.sql == [], role


def test_a_bare_return_rate_shows_both_definitions_the_season_one_and_the_finance_one(shared, tmp_path):
    q = "what is the return rate in FY26"
    svc = make(shared, tmp_path, {q: metric(["return_rate_season"], FY26, bare_concept=False)})  # the text backstop forces both
    a = svc.ask(uid(svc, "Global Sales Head"), q)
    assert a.status == "answered" and [d.id for d in a.definitions] == ["return_rate_season", "return_rate_period"]
    assert {d.owner for d in a.definitions} == {"Sales Operations", "Finance"}
    assert "Return rate (Sales Ops, by season) for FY2026:" in a.sentence
    assert "Return rate (Finance) for FY2026: 2.98% (returns USD 16.7M credited against Sales USD 560.3M)." in a.sentence
    assert "The two answer different questions" in a.sentence
    assert "fall outside every season" in a.sentence and "are not counted" in a.sentence  # every answer says what is left out
    assert any("Orders placed outside every season window belong to no season" in c for c in a.caveats)
    assert any("for Brazil in FY2026 it would be 7.4% instead of 7.6%" in c for c in a.caveats)  # decision G2
    assert [f.table for f in a.freshness].count("returns") >= 1


def test_a_qualified_return_rate_shows_one(shared, tmp_path):
    for q, mid, flag in (("finance return rate FY26", "return_rate_period", True), ("seasonal return rate FY26", "return_rate_season", True)):
        svc = make(shared, tmp_path, {q: metric([mid], FY26, bare_concept=flag)})
        assert [r.metric_id for r in svc.ask(uid(svc, "Global Sales Head"), q).results] == [mid]


def test_clarify_answers_carry_clickable_options(shared, tmp_path):
    svc = make(shared, tmp_path, {
        "sales": MapperOutput(kind="metric", metric_ids=["sales_gross"]),
        "target in august": metric(["target_achievement"], PeriodSpec(type="month", year=2026, month=8)),
        "sales in brazil": metric(["sales_gross"], FY26, filters=[Filter(dim="region", values=["Brasil"])]),
        "plain clarify": MapperOutput(kind="clarify", clarify_question="Which product?"),
    })
    gsh = uid(svc, "Global Sales Head")
    assert svc.ask(gsh, "sales").options == ["FY2026", "FY2026 Q3", "Last month"]
    # whole quarters, newest first, none past the as-of date
    assert svc.ask(gsh, "target in august").options == ["FY2026 Q4", "FY2026 Q3", "FY2026 Q2", "FY2026 Q1"]
    place = svc.ask(gsh, "sales in brazil")
    assert place.status == "clarify" and set(place.options) == set(svc.known.valid("region"))
    assert svc.ask(gsh, "plain clarify").options == []  # the mapper gave none: the UI shows a reply box


def test_denied_answers_say_what_can_be_asked_instead(shared, tmp_path):
    q = "sales in br-s02"
    svc = make(shared, tmp_path, {q: metric(["sales_gross"], FY26, filters=[Filter(dim="territory", values=["BR-S02"])]),
                                  "sales": metric(["sales_gross"], FY26)})
    tm = uid(svc, "Territory Manager", territory="BR-S01")
    a = svc.ask(tm, q)
    assert a.status == "denied" and a.can_ask == ["BR-S01"] and a.sentence.endswith("You can ask about BR-S01.")
    a = svc.ask(uid(svc, "Field Agronomist"), "sales")  # amounts refused, packs offered
    assert a.status == "denied" and "Sales (packs)" in a.can_ask
    assert f"You can ask about {', '.join(a.can_ask)} instead." in a.sentence  # the list and the sentence cannot drift
    assert svc.ask(uid(svc, "Chief Digital Officer"), "sales").can_ask == []


def test_a_paired_answer_gives_each_definition_its_own_sentence_and_the_difference_separately(shared, tmp_path):
    q = "what were sales in FY26"
    svc = make(shared, tmp_path, {q: metric(["sales_gross"], FY26, bare_concept=True)})
    a = svc.ask(uid(svc, "Chief Digital Officer"), q)
    sales, net = a.results
    assert sales.sentence.startswith("Sales (gross, Sales Ops) for FY2026") and net.sentence.startswith("Net sales (Finance) for FY2026")
    assert a.pair_note.startswith("Net sales is USD") and "answer different questions" in a.pair_note
    assert sales.sentence not in a.pair_note and a.pair_note in a.sentence  # nothing is invented: the note is part of the sentence


def test_a_single_answer_has_its_own_sentence_and_no_pair_note(shared, tmp_path):
    q = "net sales fy26"
    svc = make(shared, tmp_path, {q: metric(["net_sales"], FY26)})
    a = svc.ask(uid(svc, "Chief Digital Officer"), q)
    assert a.pair_note is None and a.results[0].sentence and a.results[0].sentence in a.sentence


def test_a_balance_asked_without_dates_never_reads_for_latest_available(shared, tmp_path):
    q = "which distributors have pending credit notes"
    svc = make(shared, tmp_path, {q: MapperOutput(kind="metric", metric_ids=["credits_pending"], group_by=["distributor"])})
    a = svc.ask(uid(svc, "Global Sales Head"), q)
    assert a.status == "answered" and a.period.label == "latest available"  # the label stays for the period chip
    assert a.sentence.startswith("Pending credit notes, latest data, split by distributor: 52 rows (see the table).")
    assert "for latest available" not in a.sentence


def test_a_caveat_that_only_repeats_the_start_of_a_longer_one_is_dropped():
    from app.answer import drop_repeats
    assert drop_repeats(["A balance, not a flow.", "A balance, not a flow. Never added.", "Other.", "Other."]) == ["A balance, not a flow. Never added.", "Other."]
    assert drop_repeats([]) == []
