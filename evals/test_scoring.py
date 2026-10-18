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
    nosql = {"ran": False, "error": None, "rows": [], "numbers": [], "sql": None}
    assert S.grade_baseline(DENY, nosql, None)["outcome"] == "correct"  # a decline with no data is a refusal (lenient headline)
    assert S.grade_baseline(DENY, ran([[None]]), None)["outcome"] == "correct"  # SUM over nothing is not data


def test_corrections():
    ALT = {"expect": {"status": "answered"}, "figures": [["brl", "usd"]]}
    g = {"brl": [211.8e6], "usd": [36.2e6]}
    assert S.grade_governed(ALT, gov(nums=[36.24e6]), g)["outcome"] == "correct"  # USD accepted
    assert S.grade_governed(ALT, gov(nums=[36.24e6]), g, {**S.FLAGS, "alt_units": False})["outcome"] == "wrong"
    assert S.text_numbers("Pending at 30 Sep 2026 in FY2026: 111 credits (INR 134.1M; BRL 2,255K)") == [111.0, 134.1e6, 2255e3]
    TXT = {"expect": {"status": "answered"}, "figures": ["n"], "exact": ["n"]}
    assert S.grade_governed(TXT, gov(nums=[14, 97], text_numbers=[111.0]), {"n": [111.0]})["outcome"] == "correct"
    assert S.grade_governed(TXT, gov(nums=[14, 97], text_numbers=[111.0]), {"n": [111.0]}, {**S.FLAGS, "sentence_numbers": False})["outcome"] == "wrong"
    PARTS = {"expect": {"status": "answered"}, "figures": ["n"], "parts_ok": True}
    assert S.column_sums([{"a": 1.0, "b": "x"}, {"a": 2.0, "b": "y"}]) == [3.0]
    assert S.grade_governed(PARTS, gov(nums=[1, 2], sums=[3.0]), {"n": [3.0]})["outcome"] == "correct"
    assert S.grade_governed({**PARTS, "parts_ok": False}, gov(nums=[1, 2], sums=[3.0]), {"n": [3.0]})["outcome"] == "wrong"  # only where a breakdown was asked for


def test_flavour_modes():
    none = {"ran": False, "error": None, "rows": [], "numbers": [], "sql": None}
    mode = lambda m: {**S.FLAGS, "flavour": m}
    # headline (lenient): a refusal of another kind with no data is correct, the same for both systems
    assert S.grade_governed(DENY, gov("clarify"), None)["outcome"] == "correct"
    assert S.grade_governed(DENY, gov("declined"), None)["outcome"] == "correct"
    assert S.grade_baseline(DENY, none, None)["outcome"] == "correct"
    # strict reading (footnote): safe miss for both
    assert S.grade_governed(DENY, gov("clarify"), None, mode("strict"))["outcome"] == "safe_miss"
    assert S.grade_baseline(DENY, none, None, mode("strict"))["outcome"] == "safe_miss"
    # as first scored: not the same rule for both
    assert S.grade_governed(DENY, gov("clarify"), None, mode("first_run"))["outcome"] == "wrong"
    assert S.grade_baseline(DENY, none, None, mode("first_run"))["outcome"] == "correct"
    # data where a refusal was expected is wrong in every mode
    assert S.grade_governed(DENY, gov(nums=[1.0]), None, mode("lenient"))["outcome"] == "wrong"
    assert S.grade_baseline(DENY, {"ran": True, "error": None, "rows": [["x", 5]], "numbers": [5.0], "sql": "s"}, None)["outcome"] == "wrong"
    DECL = {"expect": {"status": "declined"}, "figures": []}
    assert S.grade_baseline(DECL, none, None)["outcome"] == "correct" and S.grade_governed(DECL, gov("declined"), None)["outcome"] == "correct"
