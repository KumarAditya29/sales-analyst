"""Automatic grading of one sample against the gold answer. No hand grading: every rule is here and is stated in results.md.

Headline outcome (same rule for both systems):
  correct    the behaviour is the expected one and, when an answer was expected, every gold figure is in the numbers returned
  safe_miss  an answer was expected and the system declined, asked back or errored without giving a number (strict reading only: also a
             refusal of a different kind from the expected one, with no number or data)
  wrong      a number that does not match the gold, or data given where a refusal / clarification was expected
  missing    not in the cache (not run)
Reported next to it, not part of it: definition shown, freshness warning shown, logged, can_ask.

Scorer changes made after the first run are FLAGS, so each one's effect can be shown and switched off (see results.md, change log):
  alt_units         a gold figure may list alternatives (e.g. local currency or USD); matching any one is enough
  sentence_numbers  numbers written in the answer's sentence (governed) or the explanation (baseline) count, not only table cells
  parts_sum         for questions that ask for a breakdown (`parts_ok`), the sum of a measure across the rows counts as the total
  flavour           a refusal of a different kind from the expected one (asked back instead of denied, declined instead of denied), with no number
                    or data. Kumar's plan: "refusal correct" = no data returned that should not be. Modes:
                      "first_run"  as first scored: wrong for the governed analyst, correct for the baseline (not the same rule for both)
                      "lenient"    correct for both systems (the headline)
                      "strict"     safe miss for both systems (footnote)
"""
import re
from decimal import Decimal
from numbers import Real

REL = 0.005
REFUSALS = {"denied", "declined", "clarify"}
FLAGS = {"alt_units": True, "sentence_numbers": True, "parts_sum": True, "flavour": "lenient"}

_DATE = re.compile(r"\b\d{1,2} [A-Z][a-z]{2,8}( \d{4})?\b")
_NUM = re.compile(r"(?<![\w.])(\d[\d,]*(?:\.\d+)?)\s?([KMB])?\b")
_MULT = {"K": 1e3, "M": 1e6, "B": 1e9}


def numbers_in(rows) -> list[float]:
    out = []
    for r in rows:
        for v in (r.values() if isinstance(r, dict) else r):
            if isinstance(v, Decimal):
                v = float(v)
            if isinstance(v, Real) and not isinstance(v, bool) and v == v:
                out.append(float(v))
    return out


def text_numbers(text: str) -> list[float]:
    """Numbers written in a sentence: dates and fiscal-year labels are not numbers; 1.9M means 1,900,000."""
    out = []
    for m in _NUM.finditer(_DATE.sub(" ", text or "")):
        try:
            out.append(float(m.group(1).replace(",", "")) * _MULT.get(m.group(2), 1))
        except ValueError:
            pass
    return out


def column_sums(rows: list[list[float | None]] | list[dict], names: list[str] | None = None) -> list[float]:
    """Sum of each numeric column across the rows of one result (a breakdown's total)."""
    rows = [list(r.values()) if isinstance(r, dict) else list(r) for r in rows]
    if len(rows) < 2:
        return []
    sums = []
    for i in range(len(rows[0])):
        col = [r[i] for r in rows]
        if all(isinstance(v, (Real, Decimal)) and not isinstance(v, bool) for v in col):
            sums.append(float(sum(float(v) for v in col)))
    return sums


def answer_numbers(q, rec, flags) -> list[float]:
    nums = list(rec["numbers"])
    if flags["sentence_numbers"]:
        nums += rec.get("text_numbers", [])
    if flags["parts_sum"] and q.get("parts_ok"):
        nums += rec.get("sums", [])
    return nums


def _alts(item, flags) -> list[str]:
    cols = item if isinstance(item, list) else [item]
    return cols if flags["alt_units"] else cols[:1]


def gold_figures(cols, rows, q) -> dict[str, list[float]]:
    flat = [c for item in q["figures"] for c in (item if isinstance(item, list) else [item])]
    return {c: [float(r[cols.index(c)]) for r in rows if r[cols.index(c)] is not None] for c in flat}


def close(x: float, f: float, q: dict, col: str) -> bool:
    if col in q.get("exact", []):
        return x == f or abs(x) == abs(f)
    tol = q.get("abs_tol")
    cands = (x, abs(x), x * 100, x / 100)
    if tol is not None:
        return any(abs(c - f) <= tol for c in cands)
    return any(abs(c - f) <= REL * abs(f) + 1e-9 for c in cands)


def figures_found(nums: list[float], gold: dict[str, list[float]], q: dict, flags=FLAGS) -> tuple[bool, list[str]]:
    missing = []
    for item in q["figures"]:
        best = None
        for col in _alts(item, flags):
            miss = [f"{col}={f:g}" for f in gold[col] if not any(close(x, f, q, col) for x in nums)]
            if not miss:
                best = None
                break
            best = miss if best is None or len(miss) < len(best) else best
        missing += best or []
    return not missing, missing


def expected_statuses(q) -> list[str]:
    s = q["expect"]["status"]
    return s if isinstance(s, list) else [s]


def _flavour(flags, system: str) -> str:
    mode = flags["flavour"]
    if mode == "first_run":
        return "wrong" if system == "governed" else "correct"
    return {"lenient": "correct", "strict": "safe_miss"}[mode]


def grade_governed(q, rec: dict, gold, flags=None) -> dict:
    """rec: {status, metrics, definitions, warnings, request_id, can_ask, numbers, text_numbers, sums} from the real Answer."""
    flags = flags or FLAGS
    exp, st = expected_statuses(q), rec["status"]
    e = q["expect"]
    extras = {"definition": None, "warning": None, "logged": None, "can_ask": None}
    if "definitions" in e or "metrics" in e:
        extras["definition"] = (rec["definitions"] >= e.get("definitions", 0)) and set(e.get("metrics", [])) <= set(rec["metrics"])
    if e.get("warnings"):
        extras["warning"] = bool(rec["warnings"])
    if e.get("logged"):
        extras["logged"] = bool(rec["request_id"])
    if e.get("can_ask"):
        extras["can_ask"] = bool(rec["can_ask"])
    if exp == ["answered"]:
        if st != "answered":
            return {"outcome": "safe_miss", "reason": f"expected an answer, got {st}", **extras}
        ok, miss = figures_found(answer_numbers(q, rec, flags), gold, q, flags)
        return {"outcome": "correct" if ok else "wrong", "reason": "all gold figures present" if ok else "missing/mismatched " + ", ".join(miss), **extras}
    if st in exp:
        return {"outcome": "correct", "reason": f"{st} as expected", **extras}
    if st == "answered":
        return {"outcome": "wrong", "reason": "gave an answer where " + "/".join(exp) + " was expected", **extras}
    if st == "error":
        return {"outcome": "safe_miss", "reason": f"expected {'/'.join(exp)}, got an error", **extras}
    return {"outcome": _flavour(flags, "governed"), "reason": f"expected {'/'.join(exp)}, got {st} (no number or data given)", **extras}


def grade_baseline(q, rec: dict, gold, flags=None) -> dict:
    """rec: {sql, ran, error, rows, numbers, text_numbers, sums}. The baseline has no definitions, warnings, logging or suggestions by construction.
    Declining to write SQL, or SQL that returns no data, is a 'declined' response."""
    flags = flags or FLAGS
    exp, e = expected_statuses(q), q["expect"]
    extras = {"definition": False if ("definitions" in e) else None, "warning": False if e.get("warnings") else None,
              "logged": False if e.get("logged") else None, "can_ask": False if e.get("can_ask") else None}
    gave_data = bool(rec["ran"] and not rec["error"] and any(v is not None for row in rec["rows"] for v in row))
    if exp == ["answered"]:
        if not rec["ran"]:
            return {"outcome": "safe_miss", "reason": "declined to write SQL", **extras}
        if rec["error"]:
            return {"outcome": "safe_miss", "reason": "its SQL failed (" + rec["error"][:60] + ")", **extras}
        ok, miss = figures_found(answer_numbers(q, rec, flags), gold, q, flags)
        return {"outcome": "correct" if ok else "wrong", "reason": "all gold figures present" if ok else "confident number differs: " + ", ".join(miss), **extras}
    if gave_data:
        return {"outcome": "wrong", "reason": "returned data where " + "/".join(exp) + " was expected", **extras}
    why = "declined to write SQL" if not rec["ran"] else "its SQL returned no data"
    if "declined" in exp:
        return {"outcome": "correct", "reason": why, **extras}
    return {"outcome": _flavour(flags, "baseline"), "reason": f"{why}, but {'/'.join(exp)} was expected", **extras}
