import pytest

from app.mapper.bare import bare_status
from app.mapper.fake import FakeMapper
from app.mapper.schema import MapperOutput
from app.semantic.catalog import Measure, Metric, load_catalog
from app.semantic.periods import PeriodSpec
from app.service import AnalystService

cat = load_catalog()
sales = cat.metrics["sales_gross"]


@pytest.mark.parametrize("q,expected", [
    ("what were sales in FY26", True),
    ("Sales for Brazil last quarter?", True),
    ("how are SALES doing", True),
    ("what were gross sales in FY26", False),
    ("net sales FY26", False),
    ("Net Sales for India", False),
    ("Sales Ops sales for BR", False),
    ("sales operations number", False),
    ("what is Finance's sales figure", False),
    ("finance sales", False),
    ("quanto foram as vendas no último trimestre", None),   # not English: the mapper's flag decides
    ("पिछले महीने भारत की बिक्री कितनी थी", None),
    ("target achievement in FY25 Q4", None),
])
def test_bare_status_from_the_question_text(q, expected):
    assert bare_status(q, sales, cat) is expected
    assert bare_status(q, cat.metrics["net_sales"], cat) is expected  # same answer from either side of the pair


def test_metric_without_a_partner_is_never_forced():
    assert bare_status("sales target", cat.metrics["target_achievement"], cat) is None


def test_the_mechanism_covers_multi_word_terms_like_return_rate_and_active_distributors():
    def metric(id_, partner, terms, quals):
        return Metric(id=id_, name=id_, owner="x", definition="d", formula="f", date_basis="b", currency_rule="c", ctes=["si"],
                      amounts=False, dims=["region"], fact_sql="select 1", measures=[Measure(name="m", expr="1", unit="pct")], pair_with=partner, bare_terms=terms, qualifiers=quals)

    rr_a = metric("return_rate_season", "return_rate_period", ["return rate", "returns rate"], ["season", "sales ops", "finance", "usd"])
    rr_b = metric("return_rate_period", "return_rate_season", ["return rate", "returns rate"], ["season", "sales ops", "finance", "usd"])
    ad_a = metric("active_distributor_sales", "active_distributor_finance", ["active distributors", "active distributor"], ["sales ops", "finance"])
    ad_b = metric("active_distributor_finance", "active_distributor_sales", ["active distributors", "active distributor"], ["sales ops", "finance"])
    fake = cat.model_copy(update={"metrics": {m.id: m for m in (rr_a, rr_b, ad_a, ad_b)}})
    assert bare_status("what is the return rate in Brazil", rr_a, fake) is True
    assert bare_status("what is the Finance return rate", rr_a, fake) is False
    assert bare_status("how many active distributors do we have", ad_a, fake) is True
    assert bare_status("active distributors per Sales Ops", ad_a, fake) is False


@pytest.fixture(scope="module")
def parts():
    from app.access.permissions import AccessPolicy
    from app.mapper.known_values import load_known_values
    return AccessPolicy.from_warehouse(), load_known_values()


def ask(parts, tmp_path, question, flag):
    policy, known = parts
    out = MapperOutput(kind="metric", metric_ids=["sales_gross"], bare_concept=flag, period=PeriodSpec(type="fiscal_year", fiscal_year=2026))
    svc = AnalystService(FakeMapper({question: out}), catalog=cat, policy=policy, known=known,
                         requests_path=tmp_path / "r.jsonl", audit_path=tmp_path / "a.jsonl")
    uid = next(u.user_id for u in policy.users.values() if u.role == "Global Sales Head")
    return svc.ask(uid, question)


def test_a_bare_sales_shows_both_even_when_the_mapper_flag_says_otherwise(parts, tmp_path):
    a = ask(parts, tmp_path, "what were sales in FY26", flag=False)
    assert [r.metric_id for r in a.results] == ["sales_gross", "net_sales"]


def test_a_qualifier_shows_one_even_when_the_mapper_flag_says_both(parts, tmp_path):
    a = ask(parts, tmp_path, "what were gross sales in FY26", flag=True)
    assert [r.metric_id for r in a.results] == ["sales_gross"]


def test_non_english_questions_follow_the_mapper_flag(parts, tmp_path):
    q = "quanto foram as vendas no ano fiscal 2026"
    assert [r.metric_id for r in ask(parts, tmp_path, q, flag=True).results] == ["sales_gross", "net_sales"]
    assert [r.metric_id for r in ask(parts, tmp_path, q, flag=False).results] == ["sales_gross"]
