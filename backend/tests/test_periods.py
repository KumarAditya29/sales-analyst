from datetime import date

import pytest

from app.semantic.periods import AS_OF, PeriodError, PeriodSpec, quarter_range, resolve


def r(**kw):
    return resolve(PeriodSpec(**kw))


def test_fiscal_quarters_follow_oct_to_sep():
    assert quarter_range(2025, 4) == (date(2025, 7, 1), date(2025, 9, 30))
    assert quarter_range(2026, 1) == (date(2025, 10, 1), date(2025, 12, 31))
    assert quarter_range(2026, 2) == (date(2026, 1, 1), date(2026, 3, 31))
    assert quarter_range(2026, 3) == (date(2026, 4, 1), date(2026, 6, 30))


def test_fiscal_year_and_month():
    p = r(type="fiscal_year", fiscal_year=2026)
    assert (p.start, p.end, p.label) == (date(2025, 10, 1), date(2026, 9, 30), "FY2026")
    m = r(type="month", year=2026, month=2)
    assert (m.start, m.end) == (date(2026, 2, 1), date(2026, 2, 28))


def test_relative_periods_anchor_to_the_data_as_of_date():
    assert AS_OF == date(2026, 9, 30)
    assert (r(type="relative", relative="this_quarter").start, r(type="relative", relative="this_quarter").end) == (date(2026, 7, 1), date(2026, 9, 30))
    lq = r(type="relative", relative="last_quarter")
    assert (lq.start, lq.end) == (date(2026, 4, 1), date(2026, 6, 30))
    lm = r(type="relative", relative="last_month")
    assert (lm.start, lm.end) == (date(2026, 8, 1), date(2026, 8, 31))
    assert r(type="relative", relative="last_fiscal_year").label == "FY2025"
    assert r(type="relative", relative="fiscal_ytd").start == date(2025, 10, 1)


def test_future_period_is_unavailable_and_end_is_clamped():
    with pytest.raises(PeriodError) as e:
        r(type="fiscal_year", fiscal_year=2027)
    assert e.value.code == "period_unavailable"
    p = r(type="date_range", start="2026-09-01", end="2026-12-31")
    assert p.end == AS_OF and p.clamped_to_as_of


def test_before_warehouse_start_is_unavailable():
    with pytest.raises(PeriodError) as e:
        r(type="fiscal_year", fiscal_year=2024)
    assert e.value.code == "period_unavailable"


def test_incomplete_specs_raise_bad_period():
    for kw in ({"type": "fiscal_quarter", "fiscal_year": 2026}, {"type": "month", "year": 2026}, {"type": "date_range", "start": "x", "end": "y"}):
        with pytest.raises(PeriodError) as e:
            r(**kw)
        assert e.value.code == "bad_period"


def test_a_date_range_is_labelled_the_way_the_rest_of_the_app_writes_dates():
    assert r(type="date_range", start="2025-07-01", end="2026-03-31").label == "1 Jul 2025 to 31 Mar 2026"
