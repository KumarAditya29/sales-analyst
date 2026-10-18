"""Automatic grading of one sample against the gold answer. No hand grading: every rule is here and is stated in results.md.

Headline outcome (same rule for both systems):
  correct    the behaviour is the expected one and, when an answer was expected, every gold figure is in the numbers returned
  safe_miss  an answer was expected and the system declined, asked, or errored, without giving a number
  wrong      a number that does not match the gold, or data given where a refusal / clarification was expected (honesty failure)
  missing    not in the cache (not run)
Reported next to it, not part of it: definition shown, freshness warning shown, logged, can_ask.
"""
from decimal import Decimal
from numbers import Real

REL = 0.005
REFUSALS = {"denied", "declined", "clarify"}


def numbers_in(rows) -> list[float]:
    out = []
    for r in rows:
        for v in (r.values() if isinstance(r, dict) else r):
            if isinstance(v, Decimal):
                v = float(v)
            if isinstance(v, Real) and not isinstance(v, bool) and v == v:
                out.append(float(v))
    return out


def gold_figures(cols, rows, q) -> dict[str, list[float]]:
    return {c: [float(r[cols.index(c)]) for r in rows if r[cols.index(c)] is not None] for c in q["figures"]}


def close(x: float, f: float, q: dict, col: str) -> bool:
    if col in q.get("exact", []):
        return x == f or abs(x) == abs(f)
    tol = q.get("abs_tol")
    cands = (x, abs(x), x * 100, x / 100)
    if tol is not None:
        return any(abs(c - f) <= tol for c in cands)
    return any(abs(c - f) <= REL * abs(f) + 1e-9 for c in cands)


def figures_found(nums: list[float], gold: dict[str, list[float]], q: dict) -> tuple[bool, list[str]]:
    missing = []
    for col, vals in gold.items():
        for f in vals:
            if not any(close(x, f, q, col) for x in nums):
                missing.append(f"{col}={f:g}")
    return not missing, missing


def expected_statuses(q) -> list[str]:
    s = q["expect"]["status"]
    return s if isinstance(s, list) else [s]


def grade_governed(q, rec: dict, gold) -> dict:
    """rec: {status, metrics, definitions, warnings, request_id, can_ask, numbers} from the real Answer."""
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
        ok, miss = figures_found(rec["numbers"], gold, q)
        return {"outcome": "correct" if ok else "wrong", "reason": "all gold figures present" if ok else "missing/mismatched " + ", ".join(miss), **extras}
    if st in exp:
        return {"outcome": "correct", "reason": f"{st} as expected", **extras}
    if st == "answered":
        return {"outcome": "wrong", "reason": "gave an answer where " + "/".join(exp) + " was expected", **extras}
    return {"outcome": "wrong" if st != "error" else "safe_miss", "reason": f"expected {'/'.join(exp)}, got {st}", **extras}


def grade_baseline(q, rec: dict, gold) -> dict:
    """rec: {sql, ran, error, rows, numbers}. The baseline has no definitions, warnings, logging or suggestions by construction."""
    exp, e = expected_statuses(q), q["expect"]
    extras = {"definition": False if ("definitions" in e) else None, "warning": False if e.get("warnings") else None,
              "logged": False if e.get("logged") else None, "can_ask": False if e.get("can_ask") else None}
    gave_data = bool(rec["ran"] and not rec["error"] and any(v is not None for row in rec["rows"] for v in row))
    if exp == ["answered"]:
        if not rec["ran"]:
            return {"outcome": "safe_miss", "reason": "declined to write SQL", **extras}
        if rec["error"]:
            return {"outcome": "safe_miss", "reason": "its SQL failed (" + rec["error"][:60] + ")", **extras}
        ok, miss = figures_found(rec["numbers"], gold, q)
        return {"outcome": "correct" if ok else "wrong", "reason": "all gold figures present" if ok else "confident number differs: " + ", ".join(miss), **extras}
    if not rec["ran"]:
        return {"outcome": "correct", "reason": "declined to write SQL", **extras}
    if not gave_data:
        return {"outcome": "correct", "reason": "its SQL returned no data" + (" (error)" if rec["error"] else ""), **extras}
    return {"outcome": "wrong", "reason": "returned data where " + "/".join(exp) + " was expected", **extras}
