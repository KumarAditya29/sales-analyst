import pytest
from fastapi.testclient import TestClient

from app.main import app, get_service
from app.mapper.fake import FakeMapper
from app.service import AnalystService


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    d = tmp_path_factory.mktemp("logs")
    svc = AnalystService(FakeMapper(), requests_path=d / "r.jsonl", audit_path=d / "a.jsonl")
    app.dependency_overrides[get_service] = lambda: svc
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_ask_returns_every_field_of_the_answer(client):
    uid = next(u["user_id"] for u in client.get("/users").json() if u["role"] == "Global Sales Head")
    r = client.post("/ask", json={"user_id": uid, "question": "net sales"})
    assert r.status_code == 200
    a = r.json()
    for key in ("status", "sentence", "results", "definitions", "period", "filters", "freshness", "warnings", "sql", "caveats"):
        assert key in a
    assert a["status"] == "answered" and a["definitions"][0]["definition"] and a["sql"][0]["sql"].lower().startswith("with")
    assert a["period"]["label"].startswith("FY2025 Q4") and a["freshness"]


def test_unknown_user_is_404(client):
    assert client.post("/ask", json={"user_id": "U999", "question": "sales"}).status_code == 404


def test_users_and_metrics_endpoints(client):
    assert len(client.get("/users").json()) == 100
    live = {m["id"] for m in client.get("/metrics").json() if not m["deprecated"]}
    assert live == {"sales_gross", "net_sales", "target_achievement", "sales_packs", "returns", "achievement_net_of_later_returns", "sell_through_ratio",
                    "overdue", "receivables_outstanding", "disputed", "credits_pending",
                    "return_rate_period", "credit_issue_days", "return_rate_season"}


def test_requests_can_be_filtered_by_reason(client):
    users = {u["role"]: u["user_id"] for u in client.get("/users").json()}
    client.post("/ask", json={"user_id": users["Global Sales Head"], "question": "what was our gross margin"})  # undefined
    client.post("/ask", json={"user_id": users["BI Analyst"], "question": "net sales"})  # denied
    every = client.get("/requests").json()
    undefined = client.get("/requests", params={"reason": "undefined_metric"}).json()
    denied = client.get("/requests", params={"reason": "denied"}).json()
    assert {r["reason"] for r in every} >= {"undefined_metric", "denied"}
    assert undefined and {r["reason"] for r in undefined} == {"undefined_metric"}
    assert denied and {r["reason"] for r in denied} == {"denied"}
    assert len(undefined) + len(denied) <= len(every)
    assert client.get("/requests", params={"reason": "nonsense"}).status_code == 422


def _logged_request(client, user_id, question="what was our gross margin"):
    return client.post("/ask", json={"user_id": user_id, "question": question}).json()["request_id"]


def test_escalating_flags_the_existing_record_and_nothing_else(client):
    users = {u["role"]: u["user_id"] for u in client.get("/users").json()}
    gsh = users["Global Sales Head"]
    rid = _logged_request(client, gsh)
    before = next(r for r in client.get("/requests").json() if r["id"] == rid)
    assert before["escalated"] is False
    n = len(client.get("/requests").json())

    r = client.post(f"/requests/{rid}/escalate", json={"user_id": gsh})
    assert r.status_code == 200 and r.json()["escalated"] is True and r.json()["escalated_at"]
    after = next(x for x in client.get("/requests").json() if x["id"] == rid)
    assert {k: v for k, v in after.items() if k not in ("escalated", "escalated_at")} == {k: v for k, v in before.items() if k != "escalated"}
    assert len(client.get("/requests").json()) == n  # no new record
    assert [x["id"] for x in client.get("/requests", params={"escalated": True}).json()] == [rid]
    assert rid not in [x["id"] for x in client.get("/requests", params={"escalated": False}).json()]


def test_escalating_twice_keeps_the_first_time(client):
    gsh = next(u["user_id"] for u in client.get("/users").json() if u["role"] == "Global Sales Head")
    rid = _logged_request(client, gsh, "what is our churn")
    first = client.post(f"/requests/{rid}/escalate", json={"user_id": gsh}).json()
    again = client.post(f"/requests/{rid}/escalate", json={"user_id": gsh})
    assert again.status_code == 200 and again.json() == first


def test_only_the_person_who_asked_can_escalate_and_unknowns_are_404(client):
    users = {u["role"]: u["user_id"] for u in client.get("/users").json()}
    rid = _logged_request(client, users["Global Sales Head"], "what is our NPS")
    assert client.post(f"/requests/{rid}/escalate", json={"user_id": users["BI Analyst"]}).status_code == 403
    assert next(r for r in client.get("/requests").json() if r["id"] == rid)["escalated"] is False
    assert client.post("/requests/R-9999/escalate", json={"user_id": users["BI Analyst"]}).status_code == 404
    assert client.post(f"/requests/{rid}/escalate", json={"user_id": "U999"}).status_code == 404
