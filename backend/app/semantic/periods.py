"""Deterministic period resolution. Fiscal year runs Oct to Sep and is named for the year it ends in
(FY2026 = 1 Oct 2025 to 30 Sep 2026). Relative periods are anchored to the data as-of date, not the wall clock."""
import calendar
from datetime import date, timedelta
from typing import Literal

from pydantic import BaseModel

from app.config import EXTRACT_DATE

AS_OF = date.fromisoformat(EXTRACT_DATE)
DATA_START = date(2024, 7, 1)
LATEST_LABEL = "latest available"  # the period of a balance asked with no dates: the latest snapshot
Q_MONTHS = {1: (10, -1), 2: (1, 0), 3: (4, 0), 4: (7, 0)}  # quarter -> (start month, year offset from FY)

Relative = Literal[
    "this_quarter", "last_quarter", "this_month", "last_month",
    "this_fiscal_year", "last_fiscal_year", "fiscal_ytd", "last_30_days", "last_90_days",
]


class PeriodSpec(BaseModel):
    type: Literal["fiscal_year", "fiscal_quarter", "month", "date_range", "relative"]
    fiscal_year: int | None = None
    quarter: int | None = None
    year: int | None = None
    month: int | None = None
    start: str | None = None
    end: str | None = None
    relative: Relative | None = None


class ResolvedPeriod(BaseModel):
    start: date
    end: date
    label: str
    clamped_to_as_of: bool = False


class PeriodError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def _month_end(y: int, m: int) -> date:
    return date(y, m, calendar.monthrange(y, m)[1])


def fiscal_year_of(d: date) -> int:
    return d.year + 1 if d.month >= 10 else d.year


def fiscal_quarter_of(d: date) -> int:
    return {10: 1, 11: 1, 12: 1, 1: 2, 2: 2, 3: 2, 4: 3, 5: 3, 6: 3, 7: 4, 8: 4, 9: 4}[d.month]


def quarter_range(fy: int, q: int) -> tuple[date, date]:
    if q not in Q_MONTHS:
        raise PeriodError("bad_period", f"Quarter must be 1 to 4, got {q}.")
    m, off = Q_MONTHS[q]
    start = date(fy + off, m, 1)
    end = _month_end(start.year, start.month + 2)
    return start, end


def quarter_label(fy: int, q: int) -> str:
    s, e = quarter_range(fy, q)
    return f"FY{fy} Q{q} ({s.strftime('%b')} to {e.strftime('%b %Y')})"


def resolve(spec: PeriodSpec, as_of: date = AS_OF) -> ResolvedPeriod:
    t = spec.type
    if t == "fiscal_year":
        if not spec.fiscal_year:
            raise PeriodError("bad_period", "Which fiscal year?")
        start, end, label = date(spec.fiscal_year - 1, 10, 1), date(spec.fiscal_year, 9, 30), f"FY{spec.fiscal_year}"
    elif t == "fiscal_quarter":
        if not (spec.fiscal_year and spec.quarter):
            raise PeriodError("bad_period", "Which fiscal year and quarter?")
        start, end = quarter_range(spec.fiscal_year, spec.quarter)
        label = quarter_label(spec.fiscal_year, spec.quarter)
    elif t == "month":
        if not (spec.year and spec.month and 1 <= spec.month <= 12):
            raise PeriodError("bad_period", "Which month and year?")
        start, end, label = date(spec.year, spec.month, 1), _month_end(spec.year, spec.month), date(spec.year, spec.month, 1).strftime("%b %Y")
    elif t == "date_range":
        try:
            start, end = date.fromisoformat(spec.start or ""), date.fromisoformat(spec.end or "")
        except ValueError:
            raise PeriodError("bad_period", "I could not read that date range.") from None
        label = f"{start.day} {start.strftime('%b %Y')} to {end.day} {end.strftime('%b %Y')}"
    elif t == "relative":
        start, end, label = _relative(spec.relative, as_of)
    else:
        raise PeriodError("bad_period", "Unknown period type.")

    if end < start:
        raise PeriodError("bad_period", "The period ends before it starts.")
    if start > as_of:
        raise PeriodError("period_unavailable", f"{label} is after the data as-of date {as_of.isoformat()}.")
    if start < DATA_START:
        raise PeriodError("period_unavailable", f"{label} starts before the warehouse does ({DATA_START.isoformat()}).")
    clamped = end > as_of
    return ResolvedPeriod(start=start, end=min(end, as_of), label=label, clamped_to_as_of=clamped)


def _relative(kind: str | None, as_of: date) -> tuple[date, date, str]:
    fy, q = fiscal_year_of(as_of), fiscal_quarter_of(as_of)
    if kind == "this_quarter":
        return (*quarter_range(fy, q), quarter_label(fy, q))
    if kind == "last_quarter":
        fy, q = (fy, q - 1) if q > 1 else (fy - 1, 4)
        return (*quarter_range(fy, q), quarter_label(fy, q))
    if kind == "this_month":
        return date(as_of.year, as_of.month, 1), _month_end(as_of.year, as_of.month), as_of.strftime("%b %Y")
    if kind == "last_month":
        y, m = (as_of.year, as_of.month - 1) if as_of.month > 1 else (as_of.year - 1, 12)
        return date(y, m, 1), _month_end(y, m), date(y, m, 1).strftime("%b %Y")
    if kind == "this_fiscal_year":
        return date(fy - 1, 10, 1), date(fy, 9, 30), f"FY{fy}"
    if kind == "last_fiscal_year":
        return date(fy - 2, 10, 1), date(fy - 1, 9, 30), f"FY{fy - 1}"
    if kind == "fiscal_ytd":
        return date(fy - 1, 10, 1), as_of, f"FY{fy} to date"
    if kind == "last_30_days":
        return as_of - timedelta(days=29), as_of, "last 30 days"
    if kind == "last_90_days":
        return as_of - timedelta(days=89), as_of, "last 90 days"
    raise PeriodError("bad_period", "Which period do you mean?")
