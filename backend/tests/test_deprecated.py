from datetime import date

import pytest

from app.mapper.fake import FakeMapper
from app.mapper.known_values import load_known_values
from app.mapper.prompt import build_system_prompt
from app.mapper.schema import MapperOutput
from app.mapper.validate import Reject, validate
from app.requests_log import list_requests
from app.semantic.catalog import Metric, load_catalog
from app.semantic.compiler import CompileError, MetricQuery, compile_query
from app.semantic.periods import PeriodSpec
from app.service import AnalystService

cat = load_catalog()
known = load_known_values()
FY26 = PeriodSpec(type="fiscal_year", fiscal_year=2026)


def test_m03_is_in_the_catalog_as_deprecated():
    m = cat.metrics["old_bot_sales_sum"]
    assert m.deprecated and m.source_id == "M03" and not m.official
    assert m.formula == "SUM(invoice_amount_local)" and "retired" in m.deprecated_note


def test_a_question_that_maps_to_it_is_explained_not_answered_and_not_logged():
    r = validate(MapperOutput(kind="metric", metric_ids=["old_bot_sales_sum"], period=FY26), cat, known)
    assert isinstance(r, Reject) and r.status == "declined" and r.log_reason is None
    assert "one currency" in r.message and "Net sales (Finance, M02)" in r.message
    # asking for it alongside a live metric still explains rather than computing a mix
    r = validate(MapperOutput(kind="metric", metric_ids=["sales_gross", "old_bot_sales_sum"], period=FY26), cat, known)
    assert isinstance(r, Reject)


def test_it_cannot_be_compiled():
    with pytest.raises(CompileError) as e:
        compile_query(MetricQuery(metric_id="old_bot_sales_sum", start=date(2025, 10, 1), end=date(2026, 9, 30)), cat, {"sell_in": "true"})
    assert e.value.code == "deprecated_metric"


def test_service_returns_the_explanation_with_no_sql_and_no_request(tmp_path):
    q = "why is the old bot's sales number so high"
    svc = AnalystService(FakeMapper({q: MapperOutput(kind="metric", metric_ids=["old_bot_sales_sum"], period=FY26)}), catalog=cat, known=known,
                         requests_path=tmp_path / "r.jsonl", audit_path=tmp_path / "a.jsonl")
    uid = next(u.user_id for u in svc.policy.users.values() if u.role == "Global Sales Head")
    a = svc.ask(uid, q)
    assert a.status == "declined" and a.sql == [] and a.results == [] and a.request_id is None
    assert "one currency" in a.sentence and list_requests(tmp_path / "r.jsonl") == []


def test_prompt_lists_retired_metrics_separately():
    prompt = build_system_prompt(cat, known)
    live_part, retired_part = prompt.split("RETIRED", 1)
    assert "old_bot_sales_sum" in retired_part and "old_bot_sales_sum" not in live_part
    assert "- sales_gross:" in live_part


def test_a_live_metric_must_be_runnable():
    with pytest.raises(ValueError):
        Metric(id="x", name="x", owner="o", definition="d", formula="f", date_basis="b", currency_rule="c")
    with pytest.raises(ValueError):
        Metric(id="x", name="x", owner="o", definition="d", formula="f", date_basis="b", currency_rule="c", deprecated=True)
