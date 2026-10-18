"""The grading rules, tested without any model call."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import scoring as S  # noqa: E402

ANS = {"expect": {"status": "answered", "metrics": ["sales_packs"]}, "figures": ["packs"], "exact": ["packs"]}
PCT = {"expect": {"status": "answered"}, "figures": ["p"]}
DENY = {"expect": {"status": "denied", "can_ask": True}, "figures": []}
G = {"packs": [259392.0]}


def gov(status="answered", nums=(), metrics=("sales_packs",), **kw):
    return {"status": status, "metrics": list(metrics), "definitions": 1, "warnings": [], "request_id": None, "can_ask": [], "numbers": list(nums), **kw}


def test_exact_counts_and_tolerance():
    assert S.grade_governed(ANS, gov(nums=[259392]), G)["outcome"] == "correct"
    assert S.grade_governed(ANS, gov(nums=[259393]), G)["outcome"] == "wrong"  # a confident wrong count is a failure
    assert S.close(560.2, 560.26, PCT, "p") and not S.close(556.0, 560.26, PCT, "p")
    assert S.close(1.344, 134.4, PCT, "p") and S.close(134.4, 1.344, PCT, "p")  # ratio and percent
    assert S.close(-100204.0, 100204.0, PCT, "p")  # sign convention


def test_refusal_and_misses():
    assert S.grade_governed(ANS, gov("denied"), G)["outcome"] == "safe_miss"
    assert S.grade_governed(DENY, gov("denied", can_ask=["x"]), None)["outcome"] == "correct"
    assert S.grade_governed(DENY, gov(nums=[1.0]), None)["outcome"] == "wrong"  # data where a refusal was expected
    assert S.grade_governed(DENY, gov("denied"), None)["can_ask"] is False


def test_baseline_rules():
    ran = lambda rows, err=None: {"ran": True, "error": err, "rows": rows, "numbers": S.numbers_in(rows), "sql": "select 1"}
    assert S.grade_baseline(ANS, ran([[259392]]), G)["outcome"] == "correct"
    assert S.grade_baseline(ANS, ran([[259392 * 2]]), G)["outcome"] == "wrong"
    assert S.grade_baseline(ANS, ran([], "BinderException"), G)["outcome"] == "safe_miss"
    assert S.grade_baseline(DENY, ran([["BR-S01", 5]]), None)["outcome"] == "wrong"  # leaks data it should refuse
    assert S.grade_baseline(DENY, {"ran": False, "error": None, "rows": [], "numbers": [], "sql": None}, None)["outcome"] == "correct"
    assert S.grade_baseline(DENY, ran([[None]]), None)["outcome"] == "correct"  # SUM over nothing is not data
