import pytest

from app.mapper.fake import FakeMapper
from app.mapper.period_text import explicit_period
from app.mapper.schema import MapperOutput
from app.mapper.validate import Plan, Reject, validate
from app.mapper.known_values import load_known_values
from app.semantic.catalog import load_catalog
from app.service import AnalystService

cat, known = load_catalog(), load_known_values()


def spec(q):
    p = explicit_period(q)
    return p and {k: v for k, v in p.model_dump().items() if v is not None}


@pytest.mark.parametrize("question, expected", [
    ("What was our return rate in FY2026?", {"type": "fiscal_year", "fiscal_year": 2026}),
    ("return rate for fy26", {"type": "fiscal_year", "fiscal_year": 2026}),
    ("sales FY 2025", {"type": "fiscal_year", "fiscal_year": 2025}),
    ("fiscal year 2026 net sales", {"type": "fiscal_year", "fiscal_year": 2026}),
    ("Target achievement in FY25 Q4", {"type": "fiscal_quarter", "fiscal_year": 2025, "quarter": 4}),
    ("Q3 FY26 sales", {"type": "fiscal_quarter", "fiscal_year": 2026, "quarter": 3}),
    ("FY2026 Q1 returns", {"type": "fiscal_quarter", "fiscal_year": 2026, "quarter": 1}),
    ("sales in September 2025", {"type": "month", "year": 2025, "month": 9}),
    ("sales in Sep 2025?", {"type": "month", "year": 2025, "month": 9}),
    ("returns in Sept. 2025", {"type": "month", "year": 2025, "month": 9}),
    ("Quanto foi a taxa de devolução no FY2026?", {"type": "fiscal_year", "fiscal_year": 2026}),  # FY works in any language
])
def test_explicit_periods_are_read(question, expected):
    assert spec(question) == expected


@pytest.mark.parametrize("question", [
    "sales in FY2025 and FY2026",  # two periods
    "FY2026 Q1 against Q2",  # two quarters
    "sales Q3",  # a quarter with no year: fiscal or calendar?
    "sales from Jul 2025 to Mar 2026",  # a range, two months
    "sales in FY2026 for March 2026",  # a year and a month
    "what were sales last month",  # relative: the model's job
    "what were sales in the month of may",  # no year
    "return rate",
    "sales for FY2026-27",  # a split year: which fiscal year is meant?
    "sales for FY25/26",
])
def test_anything_ambiguous_is_left_alone(question):
    assert explicit_period(question) is None


def test_validate_fills_a_period_the_model_left_empty():
    out = MapperOutput(kind="metric", metric_ids=["return_rate_season"], bare_concept=True)  # no period, as Gemini sometimes does
    plan = validate(out, cat, known, "What was our return rate in FY2026?")
    assert isinstance(plan, Plan) and plan.period.label == "FY2026"
    assert (plan.period.start.isoformat(), plan.period.end.isoformat()) == ("2025-10-01", "2026-09-30")


def test_validate_still_asks_when_the_question_states_no_period():
    out = MapperOutput(kind="metric", metric_ids=["return_rate_season"])
    for q in ("What is our return rate?", "return rate Q3", None):
        r = validate(out, cat, known, q)
        assert isinstance(r, Reject) and r.status == "clarify" and r.options, q


def test_a_period_the_model_gave_is_never_overridden():
    from app.semantic.periods import PeriodSpec
    out = MapperOutput(kind="metric", metric_ids=["sales_gross"], period=PeriodSpec(type="fiscal_year", fiscal_year=2025))
    plan = validate(out, cat, known, "sales in FY2026")  # text and model disagree: the model's period stands
    assert plan.period.label == "FY2025"


def test_the_whole_question_is_answered_when_the_mapper_omits_the_period(tmp_path):
    q = "What was our return rate in FY2026?"
    svc = AnalystService(FakeMapper({q: MapperOutput(kind="metric", metric_ids=["return_rate_season"], bare_concept=True)}),
                         requests_path=tmp_path / "r.jsonl", audit_path=tmp_path / "a.jsonl")
    gsh = next(u.user_id for u in svc.policy.users.values() if u.role == "Global Sales Head")
    a = svc.ask(gsh, q)
    assert a.status == "answered" and a.period.label == "FY2026"
    assert [d.id for d in a.definitions] == ["return_rate_season", "return_rate_period"]
