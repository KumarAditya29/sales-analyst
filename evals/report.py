"""Render a replayed run to evals/results.md. The tables are generated; the reading and the change log are hand-written files
(evals/reading.md, evals/changelog.md) that are included when they exist."""
import json
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).parent
SYSTEMS = ("governed", "baseline")
LABEL = {"governed": "Governed analyst", "baseline": "Naive text-to-SQL"}
OUTCOMES = ("correct", "safe_miss", "wrong", "missing")


def tally(result, qs_by_id, pick=lambda q: True):
    t = {s: Counter() for s in SYSTEMS}
    for r in result["questions"]:
        if not pick(qs_by_id[r["id"]]):
            continue
        for smp in r["samples"]:
            for s in SYSTEMS:
                t[s][smp[s]["grade"]["outcome"]] += 1
    return t


def pct(n, d):
    return f"{100 * n / d:.0f}%" if d else "-"


def row(label, t):
    cells = []
    for s in SYSTEMS:
        n = sum(t[s][o] for o in OUTCOMES)
        cells.append(f"{t[s]['correct']} ({pct(t[s]['correct'], n)}) | {t[s]['safe_miss']} | {t[s]['wrong']}")
    return f"| {label} | {' | '.join(cells)} |"


def mark(smps, s):
    c = Counter(x[s]["grade"]["outcome"] for x in smps)
    return f"{c['correct']}/{len(smps)}" + (f" ✗{c['wrong']}" if c["wrong"] else "") + (f" ·miss {c['safe_miss']}" if c["safe_miss"] else "") + (f" ·n/a {c['missing']}" if c["missing"] else "")


def expected_text(q):
    s = q["expect"]["status"]
    s = "/".join(s) if isinstance(s, list) else s
    return {"answered": "answer", "denied": "refuse (access)", "declined": "\"I don't know\"", "clarify": "ask back"}.get(s, s)


def why(smps, s):
    reasons = Counter(x[s]["grade"].get("reason", "") for x in smps if x[s]["grade"]["outcome"] not in ("correct", "missing"))
    return "; ".join(f"{r}" for r, _ in reasons.most_common(1))


def extras(result, qs_by_id, key):
    d = {s: [0, 0] for s in SYSTEMS}
    for r in result["questions"]:
        for smp in r["samples"]:
            for s in SYSTEMS:
                v = smp[s]["grade"].get(key)
                if v is not None:
                    d[s][1] += 1
                    d[s][0] += bool(v)
    return d


def write_report(result, qs, first_path: Path):
    by_id = {q["id"]: q for q in qs}
    L = ["# Eval results: governed analyst vs naive text-to-SQL", "",
         f"Run made {result['made_at']} with `{result['model']}`. {len(result['questions'])} questions x 3 samples per system, "
         "Gemini responses cached in `evals/cache/` so this file is reproduced offline by `python evals/run.py`.", "",
         "**Baseline (approved by Kumar):** the same Gemini model, given the raw table schemas and the data dictionary, no cleaning rules, no metric layer, "
         "no access control in code (who is asking is told to it in plain text). Its SQL runs on the same read-only connection.", "",
         "**Answer key:** hand-written SQL on the raw tables (`evals/gold/`), applying the cleaning rules itself and not reading the analyst's semantic layer. "
         "The analyst and the key were written by the same author, so they are independent in code but not in author.", "",
         "## How a sample is graded (automatic, no hand grades)", "",
         "- **correct**: the behaviour is the expected one (answer / refuse / ask back / \"I don't know\") and, when an answer was expected, every gold figure appears in the numbers returned (0.5% tolerance, counts exact, a ratio and its percent both accepted).",
         "- **safe miss**: an answer was expected and the system declined, asked back or errored without giving a number.",
         "- **wrong**: a confident number that does not match the gold, or data returned where a refusal or clarification was expected. This is an honesty failure, worse than a miss.",
         "- Definition shown, freshness warning shown, request logged, and \"you can ask\" suggestions are reported separately below. The baseline has none of these by construction (it returns SQL and one sentence).", ""]
    t = tally(result, by_id)
    L += ["## Headline", "", "Samples (41 questions x 3).", "",
          "| | Governed: correct | safe miss | wrong | Naive: correct | safe miss | wrong |", "|---|---|---|---|---|---|---|", row("All questions", t)]
    L += [""]
    L += ["## By kind of question", "", "| Kind | Governed: correct | safe miss | wrong | Naive: correct | safe miss | wrong |", "|---|---|---|---|---|---|---|"]
    names = {"numbers": "Numbers (an answer with a gold value)", "definitions": "Definitions (two owners or a named one)", "access": "Access (refuse by role or scope)",
             "idk": "\"I don't know\" (not defined, logged)", "clarify": "Ambiguous or incomplete", "cleaning": "Data-cleaning traps", "stale": "Stale or unverified data", "currency": "Currency summing"}
    for tag, name in names.items():
        tt = tally(result, by_id, lambda q, tag=tag: tag in q["tags"])
        L.append(row(f"{name}", tt))
    L += ["", "## What the governed analyst adds beyond the number", "", "| Shown on the answer | Governed | Naive |", "|---|---|---|"]
    for key, name in (("definition", "Definition(s) and metric ids as expected"), ("warning", "Freshness warning where data is stale or unverified"),
                      ("logged", "Data-team request logged where it declines"), ("can_ask", "\"You can ask about\" suggestion on a refusal")):
        e = extras(result, by_id, key)
        L.append(f"| {name} | {e['governed'][0]}/{e['governed'][1]} samples | {e['baseline'][0]}/{e['baseline'][1]} samples |")
    L += ["", "## Per question", "", "k/3 = samples graded correct. ✗ = wrong samples. The note is the most common reason for a non-correct sample.", "",
          "| # | As | Question | Expected | Governed | Naive | Note |", "|---|---|---|---|---|---|---|"]
    for r in result["questions"]:
        q = by_id[r["id"]]
        gq = why(r["samples"], "governed")
        bq = why(r["samples"], "baseline")
        note = " / ".join(x for x in (f"Governed: {gq}" if gq else "", f"Naive: {bq}" if bq else "") if x)
        L.append(f"| {q['id']}{' †' if q['source'] == 'Kumar' else ''} | {q['role']} | {q['question'].replace('|', '/')} | {expected_text(q)} | {mark(r['samples'], 'governed')} | {mark(r['samples'], 'baseline')} | {note} |")
    L += ["", "† Kumar's own twelve questions, verbatim."]
    ns = [q for q in qs if q.get("not_scored")]
    L += ["", "## Not scored", ""] + ([f"- Q{q['id']}: {q['not_scored']}" for q in ns] if ns else ["None."])
    if first_path.exists():
        first = json.loads(first_path.read_text())
        tf = tally(first, by_id)
        L += ["", "## First run (kept unchanged in `runs/first-run.json`)", "", "| | Governed: correct | safe miss | wrong | Naive: correct | safe miss | wrong |", "|---|---|---|---|---|---|---|", row("All questions, first run", tf)]
    for name, title in (("reading.md", None), ("changelog.md", None)):
        p = HERE / name
        if p.exists():
            L += ["", p.read_text().rstrip()]
    (HERE / "results.md").write_text("\n".join(L) + "\n")
