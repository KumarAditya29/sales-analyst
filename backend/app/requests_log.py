"""Data-team request log (JSONL): rows are appended, and the only change to a row is an escalation by the user who asked.
The warehouse is read-only, so this lives beside the app."""
import json
import threading
from datetime import datetime, timezone
from pathlib import Path

from app.config import ROOT

LOG_PATH = ROOT / "backend" / "var" / "requests.jsonl"
REASONS = {"undefined_metric", "ambiguous", "denied", "period_unavailable", "mapper_error"}
_lock = threading.Lock()


class RequestNotFound(Exception):
    pass


class NotYourRequest(Exception):
    pass


def _read(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def log_request(user_id: str, role: str, question: str, reason: str, detail: dict, path: Path | None = None) -> str:
    if reason not in REASONS:
        raise ValueError(f"unknown request reason {reason}")
    path = path or LOG_PATH
    with _lock:
        rows = _read(path)
        rid = f"R-{len(rows) + 1:04d}"
        row = {
            "id": rid, "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "user_id": user_id, "role": role, "question": question, "reason": reason,
            "detail": detail, "status": "open", "escalated": False,
        }
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    return rid


def list_requests(path: Path | None = None, reason: str | None = None, status: str | None = None,
                  escalated: bool | None = None) -> list[dict]:
    rows = _read(path or LOG_PATH)
    return [r for r in rows if (reason is None or r["reason"] == reason) and (status is None or r["status"] == status)
            and (escalated is None or r.get("escalated", False) == escalated)]


def escalate(request_id: str, user_id: str, path: Path | None = None) -> dict:
    """The user who asked says this matters: sets escalated and escalated_at on the existing record, nothing else.
    Doing it twice changes nothing (the first escalated_at is kept)."""
    path = path or LOG_PATH
    with _lock:
        rows = _read(path)
        row = next((r for r in rows if r["id"] == request_id), None)
        if row is None:
            raise RequestNotFound(request_id)
        if row["user_id"] != user_id:
            raise NotYourRequest(request_id)
        if not row.get("escalated"):
            row["escalated"] = True
            row["escalated_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
            tmp = path.with_suffix(".tmp")
            tmp.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
            tmp.replace(path)
    return row


AUDIT_PATH = ROOT / "backend" / "var" / "asks.jsonl"


def audit(user_id: str, role: str, question: str, status: str, metric_ids: list[str], request_id: str | None,
          path: Path | None = None) -> None:
    """One line per question asked, whatever the outcome. No result rows are stored."""
    path = path or AUDIT_PATH
    row = {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "user_id": user_id, "role": role,
           "question": question, "status": status, "metric_ids": metric_ids, "request_id": request_id}
    with _lock:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
