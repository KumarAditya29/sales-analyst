"""Which users get a real answer to all four example questions in the UI?

The example questions live in frontend/src/examples.json (the UI reads the same file). A question maps to the same
metric, period and splits whoever asks, so each is mapped once with the live mapper, saved to examples_mapped.json,
and replayed for every user through the full service (authorize, compile, guard, run).

    python scripts/check_examples.py --map      map the questions with Gemini and save the snapshot
    python scripts/check_examples.py            list the users who pass all four (from the snapshot)
    python scripts/check_examples.py --check    exit 1 unless the chosen defaultUser passes all four
"""
import argparse
import json
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXAMPLES = ROOT / "frontend" / "src" / "examples.json"
SNAPSHOT = Path(__file__).with_name("examples_mapped.json")
sys.path.insert(0, str(ROOT / "backend"))

from app.mapper.fake import FakeMapper  # noqa: E402
from app.mapper.schema import MapperOutput  # noqa: E402
from app.service import AnalystService  # noqa: E402


def questions() -> list[str]:
    return [q["text"] for q in json.loads(EXAMPLES.read_text())["questions"]]


def map_with_gemini() -> dict[str, dict]:
    from app.mapper.gemini import GeminiMapper
    from app.mapper.known_values import load_known_values
    from app.mapper.prompt import build_system_prompt
    from app.semantic.catalog import load_catalog

    mapper = GeminiMapper(build_system_prompt(load_catalog(), load_known_values()))
    return {q: mapper.map(q).model_dump(mode="json") for q in questions()}


def service(snapshot: dict[str, dict]) -> AnalystService:
    tmp = Path(tempfile.mkdtemp())
    mapper = FakeMapper({q: MapperOutput.model_validate(o) for q, o in snapshot.items()})
    return AnalystService(mapper, requests_path=tmp / "requests.jsonl", audit_path=tmp / "asks.jsonl")


def run(svc: AnalystService) -> dict[str, list[str]]:
    """user_id -> status of each question, in order."""
    return {u.user_id: [svc.ask(u.user_id, q).status for q in questions()] for u in svc.policy.users.values()}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--map", action="store_true")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    if args.map:
        snap = map_with_gemini()
        SNAPSHOT.write_text(json.dumps(snap, indent=2, ensure_ascii=False) + "\n")
        for q, o in snap.items():
            print(f"{q}\n  -> {o['kind']} {o['metric_ids']} {o['period']} group_by={o['group_by']} filters={o['filters']} bare={o['bare_concept']}")
        return 0

    snap = json.loads(SNAPSHOT.read_text())
    if set(snap) != set(questions()):
        print("The snapshot does not match examples.json: run with --map.")
        return 1
    svc = service(snap)
    results = run(svc)
    passing = [uid for uid, st in results.items() if all(s == "answered" for s in st)]
    default = json.loads(EXAMPLES.read_text())["defaultUser"]
    if args.check:
        ok = default in passing
        print(f"default user {default}: {'passes all four' if ok else 'DOES NOT pass: ' + str(results.get(default))}")
        return 0 if ok else 1

    by_role = defaultdict(list)
    for uid in passing:
        u = svc.policy.users[uid]
        by_role[u.role].append(f"{uid} ({u.territory or u.sub_region or u.region or 'global'})")
    print(f"{len(passing)} of {len(results)} users pass all four.\n")
    for role, users in sorted(by_role.items()):
        print(f"{role}: {', '.join(users)}")
    print("\nWhere the others fail, per chip (number of users per status):")
    for i, q in enumerate(questions()):
        counts = defaultdict(int)
        for st in results.values():
            counts[st[i]] += 1
        print(f"  {i + 1}. {q[:60]:<60} {dict(counts)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
