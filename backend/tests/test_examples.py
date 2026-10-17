"""The UI opens as a default user with four example questions. Pin that every one of them answers for that user."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import check_examples as ex  # noqa: E402


@pytest.fixture(scope="module")
def svc():
    return ex.service(json.loads(ex.SNAPSHOT.read_text()))


def test_the_snapshot_is_for_the_questions_in_examples_json():
    assert set(json.loads(ex.SNAPSHOT.read_text())) == set(ex.questions())  # edit a chip, then run check_examples.py --map


def test_the_default_user_gets_an_answer_to_all_four_example_questions(svc):
    default = json.loads(ex.EXAMPLES.read_text())["defaultUser"]
    assert default == "U005" and svc.policy.user(default).sub_region == "BR-South"
    assert [svc.ask(default, q).status for q in ex.questions()] == ["answered"] * 4


def test_chip_answers_carry_the_figures_the_problem_statement_cites(svc):  # notes/problem.md, findings F2 and F6
    achievement, sell_through, return_rate, credits = (svc.ask("U005", q) for q in ex.questions())
    r = achievement.results[0].rows[0]
    assert (round(r["achievement_pct"]), round(r["achievement_net_pct"])) == (134, 111)
    sep = next(x for x in sell_through.results[0].rows if str(x["month"]) == "2025-09-01")
    assert (round(sep["ratio_prior_year"], 2), round(sep["ratio"], 2)) == (0.61, 0.22)
    assert len(return_rate.definitions) == 2 and credits.results[0].rows


def test_the_month_sentence_names_the_largest_fall_from_the_rows(svc):
    a = svc.ask("U005", ex.questions()[1])
    assert "9 months" in a.sentence and "7 of 9 months are below the same month a year earlier" in a.sentence
    assert "The largest fall is Sep 2025: 0.22 scans per pack against 0.61 (-64%)" in a.sentence
    assert "peer territories went from 0.56 to 0.54 (-4%)" in a.sentence
    assert "flat" not in a.sentence.lower()
