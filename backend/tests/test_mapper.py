import pytest

from app.mapper.fake import FakeMapper
from app.mapper.gemini import MapperError
from app.mapper.known_values import load_known_values
from app.mapper.schema import Filter, MapperOutput
from app.mapper.validate import Plan, Reject, validate
from app.requests_log import list_requests, log_request
from app.semantic.catalog import load_catalog
from app.semantic.periods import PeriodSpec

cat = load_catalog()
known = load_known_values()
Q = PeriodSpec(type="fiscal_quarter", fiscal_year=2025, quarter=4)


def metric(**kw):
    return MapperOutput(kind="metric", metric_ids=["sales_gross"], period=Q, **kw)


def test_valid_output_becomes_a_plan_with_normalised_filters():
    p = validate(metric(filters=[Filter(dim="sub_region", values=["br-south"])]), cat, known)
    assert isinstance(p, Plan)
    assert p.queries[0].filters == {"sub_region": ["BR-South"]}
    assert (p.period.start.isoformat(), p.period.end.isoformat()) == ("2025-07-01", "2025-09-30")


def test_unsupported_metric_is_declined_and_flagged_for_the_data_team():
    r = validate(MapperOutput(kind="unsupported", requested_concept="gross margin"), cat, known)
    assert isinstance(r, Reject) and r.status == "declined" and r.log_reason == "undefined_metric"
    assert "gross margin" in r.message


def test_hallucinated_metric_id_is_treated_as_undefined():
    r = validate(MapperOutput(kind="metric", metric_ids=["profit_margin"], period=Q), cat, known)
    assert isinstance(r, Reject) and r.log_reason == "undefined_metric"


def test_missing_period_is_a_clarification_not_a_guess():
    r = validate(MapperOutput(kind="metric", metric_ids=["sales_gross"]), cat, known)
    assert isinstance(r, Reject) and r.status == "clarify" and r.log_reason is None


def test_unknown_place_is_a_clarification_listing_options():
    r = validate(metric(filters=[Filter(dim="region", values=["Atlantis"])]), cat, known)
    assert isinstance(r, Reject) and r.status == "clarify" and "BR" in r.message


def test_dim_the_metric_does_not_support_is_declined():
    r = validate(MapperOutput(kind="metric", metric_ids=["target_achievement"], period=Q, group_by=["distributor"]), cat, known)
    assert isinstance(r, Reject) and r.status == "declined" and r.log_reason == "undefined_metric"


def test_future_period_is_declined_with_a_log_reason():
    r = validate(MapperOutput(kind="metric", metric_ids=["sales_gross"], period=PeriodSpec(type="fiscal_year", fiscal_year=2027)), cat, known)
    assert isinstance(r, Reject) and r.log_reason == "period_unavailable"


def test_fake_mapper_failure_surfaces_as_mapper_error():
    m = FakeMapper({"boom": MapperError("x")})
    with pytest.raises(MapperError):
        m.map("boom")


def test_request_log_numbers_requests_and_keeps_them_open(tmp_path):
    p = tmp_path / "r.jsonl"
    a = log_request("U050", "Territory Manager", "gross margin in BR-S01?", "undefined_metric", {"concept": "gross margin"}, p)
    b = log_request("U051", "Regional Sales Manager", "forecast?", "undefined_metric", {}, p)
    assert (a, b) == ("R-0001", "R-0002")
    rows = list_requests(p)
    assert [r["status"] for r in rows] == ["open", "open"] and rows[0]["question"].startswith("gross margin")
    with pytest.raises(ValueError):
        log_request("U1", "x", "q", "made_up", {}, p)


def test_a_balance_needs_no_period_and_uses_the_latest_snapshot():
    p = validate(MapperOutput(kind="metric", metric_ids=["overdue"]), cat, known)
    assert isinstance(p, Plan) and p.period.label == "latest available" and p.period.end.isoformat() == "2026-09-30"
    # a flow still needs one, and so does a mix of a balance and a flow
    assert validate(MapperOutput(kind="metric", metric_ids=["sales_gross"]), cat, known).status == "clarify"
    assert validate(MapperOutput(kind="metric", metric_ids=["overdue", "sales_gross"]), cat, known).status == "clarify"


def test_pending_credits_are_only_known_as_at_the_extract_date():
    ok = validate(MapperOutput(kind="metric", metric_ids=["credits_pending"]), cat, known)
    assert isinstance(ok, Plan) and ok.period.end.isoformat() == "2026-09-30"
    ok = validate(MapperOutput(kind="metric", metric_ids=["credits_pending"], period=PeriodSpec(type="fiscal_year", fiscal_year=2026)), cat, known)
    assert isinstance(ok, Plan)
    old = validate(MapperOutput(kind="metric", metric_ids=["credits_pending"], period=PeriodSpec(type="month", year=2026, month=3)), cat, known)
    assert isinstance(old, Reject) and old.status == "clarify" and "only known as at today's data" in old.message and old.log_reason is None


def test_a_clarify_from_the_model_carries_its_cleaned_options():
    out = MapperOutput(kind="clarify", clarify_question="Which metric?", clarify_options=["Sales", " Net  sales ", "Sales", "", "x" * 60, "a", "b", "c", "d", "e"])
    r = validate(out, cat, known)
    assert isinstance(r, Reject) and r.status == "clarify"
    assert r.options == ["Sales", "Net sales", "a", "b", "c", "d"]  # trimmed, de-duplicated, short, at most six


def test_a_clarify_about_a_missing_period_gets_the_standard_period_choices_when_the_model_gave_none():
    out = MapperOutput(kind="clarify", metric_ids=["sales_gross"], clarify_question="Which period would you like to see sales for?")
    assert validate(out, cat, known, "Sales by territory").options == ["FY2026", "FY2026 Q3", "Last month"]
    # the question already names a period, a period was given, or the metric is a balance: those choices would be wrong
    assert validate(out, cat, known, "Sales by territory FY2026").options == []
    given = out.model_copy(update={"period": Q})
    assert validate(given, cat, known).options == []
    balance = out.model_copy(update={"metric_ids": ["overdue"]})
    assert validate(balance, cat, known).options == []
    assert validate(MapperOutput(kind="clarify", clarify_question="Which?"), cat, known).options == []
