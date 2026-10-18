"""Run the eval. Replays from cache by default (no Gemini calls); --live fills missing cache entries.

    python evals/run.py --cost-check            6 live baseline calls + 2 governed calls: measured tokens, estimated cost of the full run
    python evals/run.py --live [--only 1,2]     fill the cache (governed 3 samples, baseline 1 per question), resumable, stops cleanly on a 429
    python evals/run.py                         replay offline, score, write evals/runs/<time>.json and evals/results.md
"""
import argparse
import json
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

import yaml

HERE = Path(__file__).parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "gold"))
sys.path.insert(0, str(ROOT / "backend"))

import baseline as B  # noqa: E402
import scoring as S  # noqa: E402
from _check import run_gold  # noqa: E402
from app import db  # noqa: E402
from app.mapper.gemini import MapperError  # noqa: E402
from app.service import AnalystService  # noqa: E402
from governed import CachedMapper  # noqa: E402
from llm_cache import Cache, NotCached  # noqa: E402

QS = yaml.safe_load((HERE / "questions.yaml").read_text())["questions"]
SAMPLES = {"governed": 3, "baseline": 1}  # Kumar, option 1: the baseline is temperature 0 and cost ~80% of the run, so it gets one sample
SYSTEMS = ("governed", "baseline")


def users() -> dict:
    cols, rows = db.run(db.connect(), "select user_id, role, region, sub_region, territory_code from users_and_roles")
    return {r[0]: dict(zip(cols, r)) for r in rows}


def governed_record(svc: AnalystService, mapper: CachedMapper, q, sample: int) -> dict:
    mapper.sample = sample
    try:
        a = svc.ask(q["user_id"], q["question"])
    except NotCached:
        return {"status": "missing"}
    nums = S.numbers_in(row for res in a.results for row in res.rows)
    sums = [s for res in a.results for s in S.column_sums([r for r in res.rows if r.get("row_type", "data") == "data"])]
    return {"status": a.status, "sentence": a.sentence, "metrics": [r.metric_id for r in a.results], "definitions": len(a.definitions),
            "warnings": a.warnings, "request_id": a.request_id, "can_ask": a.can_ask, "numbers": nums[:200], "text_numbers": S.text_numbers(a.sentence),
            "sums": sums, "sql_count": len(a.sql)}


def baseline_record(bl: B.Baseline, user: dict, q, sample: int) -> dict:
    try:
        out = bl.generate(user, q["question"], sample)
    except NotCached:
        return {"status": "missing"}
    res = B.execute(out["sql"])
    return {"status": "ran" if res["ran"] else "declined", "sql": out["sql"], "explanation": out["explanation"], **res,
            "numbers": S.numbers_in(res["rows"])[:200], "text_numbers": S.text_numbers(out["explanation"]),
            "sums": S.column_sums(res["rows"]), "rows": res["rows"][:20]}


def graded(fn, q, rec: dict, gold) -> dict:
    """The record with its grade under all scorer corrections, and under each correction switched off (for the change log)."""
    if rec["status"] == "missing":
        return {**rec, "grade": {"outcome": "missing"}}
    off = {f: fn(q, rec, gold, {**S.FLAGS, f: False})["outcome"] for f in ("alt_units", "sentence_numbers", "parts_sum")}
    modes = {m: fn(q, rec, gold, {**S.FLAGS, "flavour": m})["outcome"] for m in ("first_run", "strict")}
    return {**rec, "grade": fn(q, rec, gold, S.FLAGS), "outcome_without": off, "outcome_flavour": modes}


def regrade(res: dict) -> dict:
    """Grade a frozen run's stored records again with the final scorer. The records (answers, SQL, numbers) are not touched."""
    by_id = {q["id"]: q for q in QS}
    for r in res["questions"]:
        q = by_id[r["id"]]
        gold = None
        if q.get("gold"):
            cols, rows = run_gold(q["gold"])
            gold = S.gold_figures(cols, rows, q)
        r["governed"] = [graded(S.grade_governed, q, s, gold) for s in r["governed"]]
        r["baseline"] = graded(S.grade_baseline, q, r["baseline"], gold)
    return res


def pick(only: str | None):
    ids = {int(x) for x in only.split(",")} if only else None
    return [q for q in QS if (ids is None or q["id"] in ids) and not q.get("not_scored")]


def cost_check(args):
    """Sample 0 of six different questions on the baseline and two on the governed mapper. These fill real cache entries."""
    bl = B.Baseline(live=True)
    mp = CachedMapper(live=True)
    us = users()
    ids = [1, 12, 18, 22, 33, 35]
    bu = []
    for qid in ids:
        q = next(x for x in QS if x["id"] == qid)
        out = bl.generate(us[q["user_id"]], q["question"], 0)
        bu.append(out["usage"])
        print(f"baseline Q{qid}: {out['usage']}")
        time.sleep(args.pause)
    gu = []
    for qid in (2, 36):
        q = next(x for x in QS if x["id"] == qid)
        mp.sample = 0
        mp.map(q["question"])
        u = mp.cache.get(mp.cache.key(mp.model, mp.prompt, q["question"], 0))["usage"]
        gu.append(u)
        print(f"governed Q{qid}: {u}")
        time.sleep(args.pause)
    avg = lambda L, k: sum(u[k] for u in L) / len(L)
    n_q = len(pick(None))
    summary = {"model": bl.model, "baseline_avg": {k: avg(bu, k) for k in ("prompt", "output", "total")},
               "governed_avg": {k: avg(gu, k) for k in ("prompt", "output", "total")}, "calls": {s: n_q * n for s, n in SAMPLES.items()}}
    # Thinking tokens are billed as output and are not in "output": billable output = total - prompt.
    bill = lambda a: a["total"] - a["prompt"]
    summary["billable_output_per_call"] = {"baseline": bill(summary["baseline_avg"]), "governed": bill(summary["governed_avg"])}
    nb, ng = n_q * SAMPLES["baseline"], n_q * SAMPLES["governed"]
    summary["full_run_tokens"] = {
        "input": nb * summary["baseline_avg"]["prompt"] + ng * summary["governed_avg"]["prompt"],
        "output": nb * bill(summary["baseline_avg"]) + ng * bill(summary["governed_avg"])}
    PRICE_IN, PRICE_OUT = 0.75, 3.75  # USD per 1M tokens, gemini-3.8-flash paid standard tier to 31 Dec 2026 (ai.google.dev/gemini-api/docs/pricing, read 18 Oct 2026)
    ft = summary["full_run_tokens"]
    summary["price_usd_per_m"] = {"input": PRICE_IN, "output": PRICE_OUT}
    summary["estimated_cost_usd"] = round(ft["input"] / 1e6 * PRICE_IN + ft["output"] / 1e6 * PRICE_OUT, 2)
    print(json.dumps(summary, indent=1))
    (HERE / "runs").mkdir(exist_ok=True)
    (HERE / "runs" / "cost-check.json").write_text(json.dumps(summary, indent=1))


def live(args):
    bl, mp = B.Baseline(live=True), CachedMapper(live=True)
    us = users()
    todo = pick(args.only)
    done = 0
    try:
        for q in todo:
            for k in range(max(SAMPLES.values())):
                for name in args.systems.split(","):
                    if k >= SAMPLES[name]:
                        continue
                    key = (bl.cache.key(bl.model, bl.prompt, B.contents_for(us[q["user_id"]], q["question"]), k) if name == "baseline"
                           else mp.cache.key(mp.model, mp.prompt, q["question"], k))
                    cache = bl.cache if name == "baseline" else mp.cache
                    if cache.get(key) is not None:
                        continue
                    if name == "baseline":
                        bl.generate(us[q["user_id"]], q["question"], k)
                    else:
                        mp.sample = k
                        mp.map(q["question"])
                    done += 1
                    time.sleep(args.pause)
    except (B.RateLimited, MapperError) as e:
        print(f"stopped after {done} new calls: {e}. Run again to resume.")
        return 2
    except Exception as e:
        if getattr(e, "code", None) == 429:
            print(f"stopped after {done} new calls: quota (429). Run again to resume.")
            return 2
        raise
    print(f"{done} new calls. Cache complete for {len(todo)} questions.")
    return 0


def replay(args):
    us = users()
    bl, mp = B.Baseline(live=False), CachedMapper(live=False)
    tmp = Path(tempfile.mkdtemp())
    svc = AnalystService(mp, requests_path=tmp / "requests.jsonl", audit_path=tmp / "asks.jsonl")
    out = {"made_at": datetime.now().isoformat(timespec="seconds"), "model": mp.model, "questions": []}
    for q in pick(args.only):
        gold = None
        if q.get("gold"):
            cols, rows = run_gold(q["gold"])
            gold = S.gold_figures(cols, rows, q)
        rec = {"id": q["id"], "governed": []}
        for k in range(SAMPLES["governed"]):
            g = governed_record(svc, mp, q, k)
            rec["governed"].append(graded(S.grade_governed, q, g, gold))
        rec["baseline"] = graded(S.grade_baseline, q, baseline_record(bl, us[q["user_id"]], q, 0), gold)
        out["questions"].append(rec)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--live", action="store_true")
    ap.add_argument("--cost-check", action="store_true")
    ap.add_argument("--only")
    ap.add_argument("--save-as", help="also freeze this run as runs/<name>.json (refuses to overwrite)")
    ap.add_argument("--systems", default="governed,baseline")
    ap.add_argument("--pause", type=float, default=1.0)
    args = ap.parse_args()
    if args.cost_check:
        return cost_check(args)
    if args.live:
        return live(args)
    from report import write_report
    result = replay(args)
    (HERE / "runs").mkdir(exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    (HERE / "runs" / f"{stamp}.json").write_text(json.dumps(result, indent=1, default=str))
    missing = sum(x["grade"]["outcome"] == "missing" for r in result["questions"] for x in r["governed"] + [r["baseline"]])
    if args.save_as:
        frozen = HERE / "runs" / f"{args.save_as}.json"
        if frozen.exists():
            sys.exit(f"{frozen} already exists; frozen runs are never overwritten")
        frozen.write_text(json.dumps(result, indent=1, default=str))
        print(f"saved runs/{args.save_as}.json")
    first = HERE / "runs" / "first-run.json"
    if not first.exists() and not args.only and not missing:
        first.write_text(json.dumps(result, indent=1, default=str))
        print("saved runs/first-run.json (never overwritten)")
    runs = {n: json.loads((HERE / "runs" / f"{n}.json").read_text()) for n in ("first-run", "corrected-key") if (HERE / "runs" / f"{n}.json").exists()}
    if "corrected-key" in runs:
        runs["corrected-key"] = regrade(runs["corrected-key"])  # stage 1 stays exactly as first scored
    write_report(result, QS, first, runs)
    print(f"wrote evals/results.md ({missing} samples missing from the cache)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
