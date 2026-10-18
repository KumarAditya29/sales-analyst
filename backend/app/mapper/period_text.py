"""Deterministic backstop for the period.

The language model sometimes returns a metric with no period even though the question states one ("What was our
return rate in FY2026?"), and the user is then asked for something they already said. This reads explicit fiscal
periods from the question text and is used only to fill a period the mapper left empty, never to override one.

It reads only what is unambiguous: a fiscal year ("FY2026", "FY26"), a fiscal year with one quarter ("FY25 Q4",
"Q3 FY26"), or one named month with its year ("Sep 2025"). Two periods in one question, a split year ("FY2026-27"), a quarter with no year
(fiscal or calendar?), and anything relative are left to the mapper or to a clarifying question. Like the other
text backstop (bare.py), it only sees English month names; "FY" and "Q" tokens work in any language.
"""
import re

from app.semantic.periods import PeriodSpec

_FY = re.compile(r"(?<![A-Za-z])(?:FY|fiscal(?:\s+year)?)\s*['-]?\s*(\d{4}|\d{2})(?![\d]|[-/]\d)", re.IGNORECASE)
_Q = re.compile(r"(?<![A-Za-z0-9])Q\s*([1-4])(?![0-9])", re.IGNORECASE)
_MONTHS = {m: i + 1 for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"])}
_MONTH_YEAR = re.compile(
    r"(?<![A-Za-z])(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
    r"\.?,?\s+(\d{4})(?!\d)", re.IGNORECASE)


def explicit_period(question: str) -> PeriodSpec | None:
    fys = {int(y) if len(y) == 4 else 2000 + int(y) for y in _FY.findall(question)}
    quarters = set(_Q.findall(question))
    months = {(int(y), _MONTHS[m[:3].lower()]) for m, y in _MONTH_YEAR.findall(question)}
    if fys and months or len(fys) > 1:
        return None
    if fys:
        (fy,) = fys
        if not quarters:
            return PeriodSpec(type="fiscal_year", fiscal_year=fy)
        if len(quarters) == 1:
            return PeriodSpec(type="fiscal_quarter", fiscal_year=fy, quarter=int(next(iter(quarters))))
        return None
    if quarters:  # a quarter with no year: fiscal or calendar? ask
        return None
    if len(months) == 1:
        ((year, month),) = months
        return PeriodSpec(type="month", year=year, month=month)
    return None
