"""A currency word is the unit the user wants amounts in, not a filter, unless the user says "invoiced in" (eval Q34).
Before this rule "Brazil's sales in February 2026 in USD" kept only USD invoices, found none, and said "no data in your scope"."""
import pytest

from app.mapper.fake import FakeMapper
from app.mapper.schema import Filter, MapperOutput
from app.mapper.validate import Plan, validate
from app.semantic.periods import PeriodSpec
from app.service import AnalystService

FEB26 = PeriodSpec(type="month", year=2026, month=2)


@pytest.fixture(scope="module")
def shared():
    from app.access.permissions import AccessPolicy
    from app.mapper.known_values import load_known_values
    from app.semantic.catalog import load_catalog
    return load_catalog(), AccessPolicy.from_warehouse(), load_known_values()


def out(currency: str, **kw):
    return MapperOutput(kind="metric", metric_ids=["sales_gross"], period=FEB26, bare_concept=True,
                        filters=[Filter(dim="region", values=["BR"]), Filter(dim="currency", values=[currency])], **kw)


@pytest.mark.parametrize("question", [
    "what were Brazil's sales in February 2026 in USD?",
    "Brazil sales Feb 2026, in USD",
    "Brazil's sales in USD for February 2026",
    "Vendas do Brasil em fevereiro de 2026 em USD",  # other languages: the unit, unless the user says invoiced in
])
def test_currency_word_is_the_display_unit_not_a_filter(shared, question):
    cat, _, known = shared
    plan = validate(out("USD"), cat, known, question)
    assert isinstance(plan, Plan) and "currency" not in plan.queries[0].filters and plan.queries[0].filters["region"] == ["BR"]


@pytest.mark.parametrize("question", ["sales invoiced in USD in Feb 2026", "what was billed in USD in Feb 2026", "Sales Invoiced In USD"])
def test_invoiced_in_keeps_the_filter(shared, question):
    cat, _, known = shared
    plan = validate(out("USD"), cat, known, question)
    assert plan.queries[0].filters["currency"] == ["USD"]


def test_a_unit_that_cannot_be_shown_says_so(shared):
    cat, _, known = shared
    plan = validate(out("EUR"), cat, known, "Brazil's sales in EUR in February 2026")
    assert "currency" not in plan.queries[0].filters
    assert any("can't show them in EUR" in n and "invoiced in EUR" in n for n in plan.notes)
    assert not validate(out("USD"), cat, known, "Brazil's sales in USD in February 2026").notes  # USD is always shown


def test_brazil_february_in_usd_answers_with_the_hand_checked_total(shared, tmp_path):
    cat, policy, known = shared
    q = "what were Brazil's sales in February 2026 in USD?"
    svc = AnalystService(FakeMapper({q: out("USD")}), catalog=cat, policy=policy, known=known,
                         requests_path=tmp_path / "r.jsonl", audit_path=tmp_path / "a.jsonl")
    uid = next(u.user_id for u in policy.users.values() if u.role == "Global Sales Head")
    a = svc.ask(uid, q)
    assert a.status == "answered"
    rows = [r for res in a.results if res.metric_id == "sales_gross" for r in res.rows]
    brl = next(r for r in rows if r.get("currency") == "BRL")  # one currency in Brazil, so its row carries the USD figure
    assert abs(brl["sales_usd"] - 11_726_717) < 2  # evals/gold/q34.sql, written on the raw tables
    assert "no data" not in a.sentence
