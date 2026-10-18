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


def tally(result, by_id, pick=lambda q: True):
    t = {v: Counter() for v, _ in VARIANTS}
    for r in result["questions"]:
        if pick(by_id[r["id"]]):
            for v, _ in VARIANTS:
                for x in graded(r, v):
                    t[v][x["grade"]["outcome"]] += 1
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


def write_report(result, qs, first_path: Path):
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
    L += ["## Headline", "", "Cells are **correct / safe miss / wrong**, counted per sample. The first two columns are the like-for-like comparison.", "",
          head, "|---|---|---|---|", trio("All questions", t), ""]
    L += ["## By kind of question", "", head, "|---|---|---|---|"]
    names = {"numbers": "Numbers (an answer with a gold value)", "definitions": "Definitions (two owners or a named one)", "access": "Access (refuse by role or scope)",
             "idk": "\"I don't know\" (not defined, logged)", "clarify": "Ambiguous or incomplete", "cleaning": "Data-cleaning traps", "stale": "Stale or unverified data", "currency": "Currency summing"}
    for tag, name in names.items():
        L.append(trio(name, tally(result, by_id, lambda q, tag=tag: tag in q["tags"])))
    L += ["", "## What the governed analyst adds beyond the number", "", "Governed first sample against the naive one, samples where the check applies.", "",
          "| Shown on the answer | Governed | Naive |", "|---|---|---|"]
    for key, name in (("definition", "Definition(s) and metric ids as expected"), ("warning", "Freshness warning where data is stale or unverified"),
                      ("logged", "Data-team request logged where it declines"), ("can_ask", "\"You can ask about\" suggestion on a refusal")):
        L.append(f"| {name} | {extras(result, key, 'g1')} | {extras(result, key, 'n1')} |")
    L += ["", "## Per question", "", "Governed 1st = the first sample, the one in the headline. Governed k/3 = samples graded correct. ✓ correct, miss = safe miss, ✗ wrong.", "",
          "| # | As | Question | Expected | Governed 1st | Governed k/3 | Naive | Note |", "|---|---|---|---|---|---|---|---|"]
    for r in result["questions"]:
        q = by_id[r["id"]]
        k = sum(x["grade"]["outcome"] == "correct" for x in r["governed"])
        gq, bq = reason(r["governed"]), reason([r["baseline"]])
        note = " / ".join(x for x in (f"Governed: {gq}" if gq else "", f"Naive: {bq}" if bq else "") if x)
        L.append(f"| {q['id']}{' †' if q['source'] == 'Kumar' else ''} | {q['role']} | {q['question'].replace('|', '/')} | {expected_text(q)} | "
                 f"{short(r['governed'][0])} | {k}/{len(r['governed'])} | {short(r['baseline'])} | {note} |")
    L += ["", "† Kumar's own twelve questions, verbatim."]
    ns = [q for q in qs if q.get("not_scored")]
    L += ["", "## Not scored", ""] + ([f"- Q{q['id']}: {q['not_scored']}" for q in ns] if ns else ["None."])
    if first_path.exists():
        tf = tally(json.loads(first_path.read_text()), by_id)
        L += ["", "## First run (kept unchanged in `runs/first-run.json`)", "", head, "|---|---|---|---|", trio("All questions, first run", tf)]
    for name in ("reading.md", "changelog.md"):
        p = HERE / name
        if p.exists():
            L += ["", p.read_text().rstrip()]
    (HERE / "results.md").write_text("\n".join(L) + "\n")
