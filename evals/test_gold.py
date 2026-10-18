"""Gold SQL and question-set checks. No Gemini key needed: python -m pytest evals/"""
import re
import sys
from pathlib import Path

import pytest
import yaml

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE / "gold"))
from _check import run_gold  # noqa: E402

QS = yaml.safe_load((HERE / "questions.yaml").read_text())["questions"]
LIVE_METRICS = {"sales_gross", "net_sales", "target_achievement", "achievement_net_of_later_returns", "sales_packs", "returns",
                "sell_through_ratio", "overdue", "receivables_outstanding", "disputed", "credits_pending", "return_rate_period",
                "credit_issue_days", "return_rate_season"}
ROLES = {"BI Analyst", "Chief Digital Officer", "Field Agronomist", "Global Finance Controller", "Global Sales Head",
         "Key Account Manager", "Loyalty Program Manager", "Regional Finance Controller", "Regional Sales Manager",
         "Sales Operations Analyst", "Territory Manager"}
GOLD = [q for q in QS if q.get("gold") and not q.get("not_scored")]


def one(name):
    cols, rows = run_gold(name)
    return dict(zip(cols, rows[0])), cols, rows


@pytest.mark.parametrize("q", GOLD, ids=lambda q: f"q{q['id']:02d}")
def test_gold_runs_and_has_every_figure(q):
    cols, rows = run_gold(q["gold"])
    assert rows, "gold returned no rows"
    flat = [c for item in q["figures"] for c in (item if isinstance(item, list) else [item])]
    assert set(flat) <= set(cols)
    for c in flat:
        assert any(r[cols.index(c)] is not None for r in rows), f"{c} is null"


# Values pinned to the findings (notes/findings.md, found earlier with separate queries).
def test_pinned_findings():
    r, _, _ = one("q01"); assert (r["gross_pct"], r["net_pct"]) == (134.4, 110.6)
    r, _, _ = one("q02"); assert abs(r["sales_usd"] / 1e6 - 560.3) < 0.05 and abs(r["net_sales_usd"] / 1e6 - 508.4) < 0.05
    r, _, rows = one("q13"); assert abs(dict(rows)["net_sales"] / 1e6 - 146.48) < 0.01
    r, _, _ = one("q15"); assert abs(r["outstanding_usd"] / 1e6 - 152.7) < 0.05
    r, _, _ = one("q16"); assert r["distributors"] == 12 and abs(r["disputed_usd"] / 1e6 - 0.86) < 0.01
    r, _, _ = one("q18"); assert r["pending"] == 111 and abs(r["usd"] / 1e6 - 1.91) < 0.01
    r, _, _ = one("q20"); assert r["packs"] == 284349
    _, _, rows = one("q24"); assert dict((a, b) for a, b, _ in rows)[None] == 181626
    _, _, rows = one("q26"); assert [x for x in rows if x[0] == "2025-09"][0][1:] == (0.22, 0.61)
    r, _, _ = one("q27"); assert (r["returned_packs"], r["sold_packs"], r["seasonal_return_rate_pct"]) == (166990, 911108, 18.33)
    r, _, _ = one("q28"); assert r["finance_return_rate_pct"] == 7.6
    r, _, _ = one("q30"); assert (round(r["gross_pct"]), round(r["net_pct"])) == (105, 90)


def test_q11_usd_matches_the_findings():
    r, _, _ = one("q11"); assert abs(r["outstanding_brl"] / r["outstanding_usd"] - 5.84) < 0.1  # BRL per USD in Aug 2026, inside the data's range


def test_traps_change_the_answer():
    r, _, _ = one("q32"); assert r["naive_sum_inr"] > r["sales_inr"] * 1.01  # duplicates counted twice
    r, _, _ = one("q33"); assert r["sales_inr"] > r["naive_by_code_inr"] * 1.05 and r["lines_with_other_code"] > 0


def test_coverage():
    assert len(QS) == 41 and [q["id"] for q in QS] == list(range(1, 42))
    assert LIVE_METRICS <= {m for q in QS for m in q["expect"].get("metrics", [])}
    assert {q["role"] for q in QS} == ROLES
    st = lambda q: q["expect"]["status"] if isinstance(q["expect"]["status"], list) else [q["expect"]["status"]]
    assert sum(st(q) == ["denied"] for q in QS) >= 4
    assert sum("clarify" in st(q) for q in QS) >= 3
    assert sum(st(q) == ["declined"] for q in QS) >= 4
    assert sum(bool("stale" in q["tags"] or q["expect"].get("warnings")) for q in QS) >= 2
    assert {q.get("trap") for q in QS} >= {"duplicates", "negative_lines", "legacy_codes", "missing_fx"}


def test_kumars_twelve_are_verbatim():
    rows = {}
    for line in (HERE / "my-questions.md").read_text().splitlines():
        m = re.match(r"\|\s*(\d+)\s*\|([^|]*)\|([^|]*)\|", line)
        if m:
            rows[int(m.group(1))] = m.group(3).strip()
    fill = {5: ("[name]", "Paranum Krishi Kendra"), 7: ("[name]", "Comercial Agricola Rilanis")}
    for q in QS[:12]:
        want = rows[q["id"]]
        if q["id"] in fill:
            want = want.replace(*fill[q["id"]])
            want = want.replace("the distributor Paranum", "the distributor Paranum")
        assert q["question"] == want, f"Q{q['id']} differs from my-questions.md"
