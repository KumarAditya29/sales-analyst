"""Render a replayed run to evals/results.md. The tables are generated; the reading and the change log are hand-written files
(evals/reading.md, evals/changelog.md) that are included when they exist."""
import json
from collections import Counter
from pathlib import Path

HERE = Path(__file__).parent
OUTCOMES = ("correct", "safe_miss", "wrong", "missing")
VARIANTS = (("g1", "Governed, first sample"), ("n1", "Naive text-to-SQL, its one sample"), ("g3", "Governed, all 3 samples"))


def graded(r, v):
    """The graded samples of one question for a variant: g1 = governed sample 1, n1 = the baseline's sample, g3 = all governed samples."""
    return {"g1": r["governed"][:1], "n1": [r["baseline"]], "g3": r["governed"]}[v]


def outcome_of(x, mode=None):
    return x["grade"]["outcome"] if mode is None or "outcome_flavour" not in x else x["outcome_flavour"][mode]


def tally(result, by_id, pick=lambda q: True, mode=None):
    t = {v: Counter() for v, _ in VARIANTS}
    for r in result["questions"]:
        if pick(by_id[r["id"]]):
            for v, _ in VARIANTS:
                for x in graded(r, v):
                    t[v][outcome_of(x, mode)] += 1
    return t


def cell(c):
    n = sum(c[o] for o in OUTCOMES)
    return f"{c['correct']} / {c['safe_miss']} / {c['wrong']}" + (f" ({100 * c['correct'] / n:.0f}% correct)" if n else "")


def trio(label, t):
    return f"| {label} | {cell(t['g1'])} | {cell(t['n1'])} | {cell(t['g3'])} |"


def expected_text(q):
    s = q["expect"]["status"]
    s = "/".join(s) if isinstance(s, list) else s
    return {"answered": "answer", "denied": "refuse (access)", "declined": "\"I don't know\"", "clarify": "ask back"}.get(s, s)


def short(x):
    o = x["grade"]["outcome"]
    return {"correct": "✓", "safe_miss": "miss", "wrong": "✗", "missing": "n/a"}[o]


def reason(xs):
    c = Counter(x["grade"].get("reason", "") for x in xs if x["grade"]["outcome"] not in ("correct", "missing"))
    return c.most_common(1)[0][0] if c else ""


def extras(result, key, variant):
    ok = n = 0
    for r in result["questions"]:
        for x in graded(r, variant):
            v = x["grade"].get(key)
            if v is not None:
                n += 1
                ok += bool(v)
    return f"{ok}/{n}"


STAGES = (("first-run", "1. First run, as scored"), ("corrected-key", "2. Corrected key and scorer (analyst unchanged)"), (None, "3. After the analyst fixes (this run)"))

SCORER_CHANGES = {
    "alt_units": ("Q11: the gold was in BRL but the analyst states receivables in USD (Finance M08). A figure may now list alternatives; either BRL or USD counts, for both systems.", "Q11"),
    "sentence_numbers": ("Q18: the answer's sentence says \"111 credits\", which is not a table cell. Numbers written in the answer's sentence count (governed) and in the explanation (baseline).", "Q18"),
    "parts_sum": ("Q13, Q22, Q24: the question asks for a breakdown, so parts that add up to the gold total count (Kumar's rule; Q22's text does not literally say \"by distributor\"; Q24 asks \"by reason\"). Only for questions marked `parts_ok`; applies to both systems.", "Q13, Q22, Q24"),
    "flavour": ("Q6, Q23 (and the baseline's declines on Q6, Q7, Q21, Q23, Q25): a refusal of a different kind from the expected one (asked back or declined instead of denied), with no number and no data, is **correct**, for both systems. This is Kumar's own definition of \"refusal correct\": no data returned that should not be. The strict reading is in the footnote under the headline.", "Q6, Q23"),
}
ANALYST_CHANGES = (
    ("Currency word = display unit, not a filter", "Q34. \"in USD\" was read as a filter, Brazil has no USD invoices, and the answer said \"no data in your scope\". Now a currency filter is dropped unless the question says \"invoiced in\" / \"billed in\" (code in `validate.py`; no prompt change). Tests: `backend/tests/test_currency_display.py`."),
    ("Access check before a question back or a \"no definition\"", "Q6, Q23. The measure the mapper named, or the one whose name or synonym the undefined concept contains, is checked against the role first (code in `service.py`; no prompt change). Tests: `backend/tests/test_access_first.py`."),
)


def first_sample(r, system):
    return r["governed"][0] if system == "governed" else r["baseline"]


def diff(a, b, system):
    """Questions whose outcome differs between two runs, as 'Q6 wrong>safe miss'."""
    out = []
    for x, y in zip(a["questions"], b["questions"]):
        o, n = first_sample(x, system)["grade"]["outcome"], first_sample(y, system)["grade"]["outcome"]
        if o != n:
            out.append(f"Q{x['id']} {o.replace('_', ' ')}>{n.replace('_', ' ')}")
    return out


def change_log(corrected, current):
    L = ["## Change log", "", "Nothing here was done to raise a score without being listed. The first run is kept unchanged in `runs/first-run.json`; the corrected-key run is frozen in `runs/corrected-key.json`.", "",
         "### Scorer and key changes (agreed with Kumar; stage 1 to stage 2, no analyst change)", "",
         "| Change | Why | Effect on governed (first sample) | Effect on naive |", "|---|---|---|---|"]
    for flag, (why, _) in SCORER_CHANGES.items():
        eff = {}
        for system in ("governed", "baseline"):
            ch = []
            for r in corrected["questions"]:
                s = first_sample(r, system)
                off = s["outcome_flavour"]["first_run"] if flag == "flavour" else s["outcome_without"][flag]
                on = s["grade"]["outcome"]
                if off != on:
                    ch.append(f"Q{r['id']} {off.replace('_', ' ')}>{on.replace('_', ' ')}")
            eff[system] = ", ".join(ch) or "none"
        L.append(f"| `{flag}` | {why} | {eff['governed']} | {eff['baseline']} |")
    L += ["", "Left as scored by Kumar's decision: **Q4** stays wrong. Its numbers (13 credit notes, INR 11,730,619) were right, but it answered per distributor and not as a list of credit notes.", "",
          "### Analyst changes (agreed with Kumar; stage 2 to stage 3)", "", "| Change | Why | Governed (first sample) | Naive |", "|---|---|---|---|"]
    gd, nd = ", ".join(diff(corrected, current, "governed")) or "none", ", ".join(diff(corrected, current, "baseline")) or "none"
    for name, why in ANALYST_CHANGES:
        L.append(f"| {name} | {why} | see the total below | unchanged |")
    L += ["", f"Total effect of both analyst changes on the governed first sample: {gd}. On the naive baseline: {nd} (it was not touched).", "",
          "No Gemini call was made for the corrections or the analyst fixes: both changes sit after the mapper, so the cached mapper responses were replayed through the changed code."]
    return L


def trail(name_q, system, runs, current):
    syms = []
    for n in ("first-run", "corrected-key"):
        if n in runs:
            r = next(x for x in runs[n]["questions"] if x["id"] == name_q)
            syms.append(short(first_sample(r, system)))
    r = next(x for x in current["questions"] if x["id"] == name_q)
    syms.append(short(first_sample(r, system)))
    return syms[0] if len(set(syms)) == 1 else " > ".join(syms)


def write_report(result, qs, first_path: Path, runs: dict):
    by_id = {q["id"]: q for q in qs}
    L = ["# Eval results: governed analyst vs naive text-to-SQL", "",
         f"Run made {result['made_at']} with `{result['model']}`. {len(result['questions'])} questions. Gemini responses are cached in `evals/cache/`, "
         "so this file is reproduced offline by `python evals/run.py`.", "",
         "**Baseline (approved by Kumar):** the same Gemini model, given the raw table schemas and the data dictionary, no cleaning rules, no metric layer, "
         "no access control in code (who is asking is told to it in plain text). Its SQL runs on the same read-only connection.", "",
         "**Why the baseline has one sample and the governed analyst three:** each baseline call costs about 5x a governed one, because the model spends about 5,000 "
         "thinking tokens writing SQL against the raw schema. Three samples of everything was USD 3.07, over the budget Kumar set (about USD 1.80). Both run at "
         "temperature 0. The governed mapper was the one that showed run-to-run variation earlier (about 1 call in 7 dropped a stated period), so it kept three. "
         "**The headline compares like for like: the governed analyst's first sample against the baseline's single sample.** The governed k of 3 is a second column. "
         "The baseline's run-to-run spread is not measured, so a close result between the two should not be read as a tie or a win.", "",
         "**Answer key:** hand-written SQL on the raw tables (`evals/gold/`), applying the cleaning rules itself and not reading the analyst's semantic layer. "
         "The analyst and the key were written by the same author, so they are independent in code but not in author.", "",
         "## How a sample is graded (automatic, no hand grades)", "",
         "- **correct**: the behaviour is the expected one (answer / refuse / ask back / \"I don't know\") and, when an answer was expected, every gold figure appears in the numbers returned (0.5% tolerance, counts exact, a ratio and its percent both accepted).",
         "- **safe miss**: an answer was expected and the system declined, asked back or errored without giving a number.",
         "- **wrong**: a confident number that does not match the gold, or data returned where a refusal or clarification was expected. This is an honesty failure, worse than a miss.",
         "- Definition shown, freshness warning shown, request logged, and \"you can ask\" suggestions are reported separately below. The baseline has none of these by construction (it returns SQL and one sentence).", ""]
    t = tally(result, by_id)
    head = "| | Governed, first sample | Naive, one sample | Governed, all 3 samples |"
    L += ["## Headline: three stages", "", "Cells are **correct / safe miss / wrong**, counted per sample. The first two columns of each row are the like-for-like comparison. Refusal scoring has a strict reading, in footnote ¹.", "",
          head, "|---|---|---|---|"]
    for name, label in STAGES:
        res = result if name is None else runs.get(name)
        if res:
            L.append(trio(label, tally(res, by_id)))
    L += ["Stage 1 is the score as first produced. Stage 2 changes only the answer key and the scorer, applied to both systems. Stage 3 also includes two analyst fixes. "
          "The naive baseline is not changed in any stage, so its stage 1 to stage 2 move is entirely the scorer. See the change log at the bottom.", "",
          "**The fixes after the first run were made on the same 41 questions, so the stage 3 score is not a held-out score. The first-run score is the one to trust.**", ""]
    strict = [f"stage {i}: governed {cell(tally(res, by_id, mode='strict')['g1'])}, naive {cell(tally(res, by_id, mode='strict')['n1'])}"
              for i, res in ((2, runs.get("corrected-key")), (3, result)) if res]
    L += ["¹ **Strict reading of refusals** (footnote, not the headline). In the headline, a refusal of a different kind from the expected one, with no number and no data, is correct for both systems, "
          "because the plan defines \"refusal correct\" as no data returned that should not be. Strictly, such a refusal would be a safe miss. "
          "Only refusal questions move, and only the baseline's declines (Q6, Q7, Q21, Q23, Q25: no SQL, no data) are affected at stage 3. Under the strict reading, " + "; ".join(strict) + ".", ""]
    L += ["## By kind of question (stage 3)", "", head, "|---|---|---|---|"]
    names = {"numbers": "Numbers (an answer with a gold value)", "definitions": "Definitions (two owners or a named one)", "access": "Access (refuse by role or scope)",
             "idk": "\"I don't know\" (not defined, logged)", "clarify": "Ambiguous or incomplete", "cleaning": "Data-cleaning traps", "stale": "Stale or unverified data", "currency": "Currency summing"}
    for tag, name in names.items():
        L.append(trio(name, tally(result, by_id, lambda q, tag=tag: tag in q["tags"])))
    L += ["", "## What the governed analyst adds beyond the number", "", "Governed first sample against the naive one, samples where the check applies.", "",
          "| Shown on the answer | Governed | Naive |", "|---|---|---|"]
    for key, name in (("definition", "Definition(s) and metric ids as expected"), ("warning", "Freshness warning where data is stale or unverified"),
                      ("logged", "Data-team request logged where it declines"), ("can_ask", "\"You can ask about\" suggestion on a refusal")):
        L.append(f"| {name} | {extras(result, key, 'g1')} | {extras(result, key, 'n1')} |")
    L += ["", "## Per question", "", "Governed 1st and Naive show the outcome at stage 1 > 2 > 3 when it moved, otherwise one symbol. Governed k/3 = samples correct at stage 3. ✓ correct, miss = safe miss, ✗ wrong.", "",
          "| # | As | Question | Expected | Governed 1st | Governed k/3 | Naive | Note |", "|---|---|---|---|---|---|---|---|"]
    for r in result["questions"]:
        q = by_id[r["id"]]
        k = sum(x["grade"]["outcome"] == "correct" for x in r["governed"])
        gq, bq = reason(r["governed"]), reason([r["baseline"]])
        note = " / ".join(x for x in (f"Governed: {gq}" if gq else "", f"Naive: {bq}" if bq else "", q.get("row_note", "")) if x)
        L.append(f"| {q['id']}{' †' if q['source'] == 'Kumar' else ''} | {q['role']} | {q['question'].replace('|', '/')} | {expected_text(q)} | "
                 f"{trail(q['id'], 'governed', runs, result)} | {k}/{len(r['governed'])} | {trail(q['id'], 'baseline', runs, result)} | {note} |")
    L += ["", "† Kumar's own twelve questions, verbatim."]
    ns = [q for q in qs if q.get("not_scored")]
    L += ["", "## Not scored", ""] + ([f"- Q{q['id']}: {q['not_scored']}" for q in ns] if ns else ["None."])
    if "corrected-key" in runs:
        L += [""] + change_log(runs["corrected-key"], result)
    notes = [q for q in qs if q.get("note")]  # the per-row `row_note` is shown in the per-question table only
    if notes:
        L += ["", "## Notes on the key", ""] + [f"- **Q{q['id']}**: {q['note']}" for q in notes]
    for name in ("reading.md",):
        p = HERE / name
        if p.exists():
            L += ["", p.read_text().rstrip()]
    (HERE / "results.md").write_text("\n".join(L) + "\n")
