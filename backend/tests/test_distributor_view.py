import pytest
from fastapi.testclient import TestClient

from app import db
from app.main import app, get_service
from app.mapper.fake import FakeMapper
from app.service import AnalystService

con = db.connect()


@pytest.fixture(scope="module")
def svc(tmp_path_factory):
    d = tmp_path_factory.mktemp("logs")
    return AnalystService(FakeMapper(), requests_path=d / "r.jsonl", audit_path=d / "a.jsonl")


@pytest.fixture(scope="module")
def client(svc):
    app.dependency_overrides[get_service] = lambda: svc
    yield TestClient(app)
    app.dependency_overrides.clear()


def user_of(svc, role, **attrs):
    return next(u for u in svc.policy.users.values() if u.role == role and all(getattr(u, k) == v for k, v in attrs.items()))


def disputing(region):
    return con.execute("""select a.distributor_id, d.territory_code from receivables_aging a join distributors d using (distributor_id)
                          where a.snapshot_date = date '2026-08-31' and a.disputed_local > 0 and d.region_code = ? order by 1""", [region]).fetchall()


def rows(section, metric_id):
    return next(r for r in section.results if r.metric_id == metric_id).rows


def test_tm_sees_both_sections_for_a_distributor_in_their_territory(svc):
    did, terr = disputing("IN")[0]
    v = svc.distributor_view(user_of(svc, "Territory Manager", territory=terr).user_id, did)
    assert v.distributor["id"] == did and v.distributor["territory"] == terr and v.distributor["region"] == "IN"
    credits, owed = v.sections["pending_credits"], v.sections["amounts_owed"]
    assert credits.available and owed.available
    listed = rows(credits, "credits_pending")
    assert listed and all(r["pending_credits"] == 1 and r["currency"] == "INR" for r in listed)
    total = [r for r in credits.results if r.columns and "credit" not in [c.name for c in r.columns]][0].rows[0]
    assert total["pending_credits"] == len(listed) and total["past_policy_credits"] == len(listed)  # all past the 30-day policy
    assert sum(r["pending_local"] for r in listed) == pytest.approx(total["pending_local"], rel=1e-9)
    assert rows(owed, "disputed")[0]["disputed_usd"] > 0 and rows(owed, "disputed")[0]["disputing_distributors"] == 1
    assert rows(owed, "receivables_outstanding")[0]["outstanding_usd"] >= rows(owed, "overdue")[0]["overdue_usd"] > 0
    assert v.not_available[0].item == "Stock in channel" and "No governed definition" in v.not_available[0].reason
    assert v.scope == [f"your territory ({terr})"]
    assert all(f"terr = '{terr}'" in s.sql for s in credits.sql + owed.sql)
    assert v.warnings == []  # India is fresh
    # every section carries the caveats of the metrics it ran (a balance at a month end; credits as at the extract date), without repeats
    assert any("month end" in c for c in owed.caveats) and any("extract date" in c for c in credits.caveats)
    for c in (*owed.caveats, *credits.caveats):  # no caveat only repeats the start of another
        assert not any(o != c and o.startswith(c) for o in (*owed.caveats, *credits.caveats)), c
    assert sum("A balance at a month end" in c for c in owed.caveats) == 1


def test_brazil_distributor_shows_the_freshness_problems(svc):
    did, terr = disputing("BR")[0]
    v = svc.distributor_view(user_of(svc, "Territory Manager", territory=terr).user_id, did)
    assert any("Brazil receivables for 31 Aug 2026" in w and "unverified" in w for w in v.warnings)
    assert any("Brazil scheme credits are loaded through 21 Sep 2026" in w for w in v.warnings)
    assert {f.table for f in v.freshness} == {"schemes_and_credits", "receivables_aging", "fx_rates"}


def test_a_distributor_outside_the_scope_is_refused_with_a_reason(svc):
    from app.service import ViewDenied
    did, terr = disputing("IN")[0]
    other = next(u for u in svc.policy.users.values() if u.role == "Territory Manager" and u.territory != terr)
    with pytest.raises(ViewDenied) as e:
        svc.distributor_view(other.user_id, did)
    assert "outside your territory" in str(e.value)


def test_kam_sees_only_assigned_distributors(svc):
    kam = next(u for u in svc.policy.users.values() if u.role == "Key Account Manager")
    mine, theirs = svc.policy.kam[kam.user_id][0], next(i for i in svc.policy.dist_info if i not in svc.policy.kam[kam.user_id])
    assert svc.distributor_view(kam.user_id, mine).sections["amounts_owed"].available
    from app.service import ViewDenied
    with pytest.raises(ViewDenied):
        svc.distributor_view(kam.user_id, theirs)


def test_role_limited_users_get_the_sections_they_may_see(svc):
    did, terr = disputing("IN")[0]
    soa = user_of(svc, "Sales Operations Analyst", region="IN")
    v = svc.distributor_view(soa.user_id, did)
    assert v.sections["pending_credits"].available and not v.sections["amounts_owed"].available
    assert "no access to receivables" in v.sections["amounts_owed"].reason and v.sections["amounts_owed"].results == []


@pytest.mark.parametrize("role", ["Chief Digital Officer", "Field Agronomist", "BI Analyst"])
def test_roles_with_no_distributor_level_access_are_refused(svc, role):
    from app.service import ViewDenied
    did, _ = disputing("IN")[0]
    with pytest.raises(ViewDenied):
        svc.distributor_view(user_of(svc, role).user_id, did)


def test_http_codes(client, svc):
    did, terr = disputing("IN")[0]
    tm = user_of(svc, "Territory Manager", territory=terr).user_id
    ok = client.get(f"/distributors/{did}", params={"user_id": tm})
    assert ok.status_code == 200 and set(ok.json()["sections"]) == {"pending_credits", "amounts_owed"}
    assert client.get("/distributors/D9999", params={"user_id": tm}).status_code == 404
    assert client.get(f"/distributors/{did}", params={"user_id": "U999"}).status_code == 404
    cdo = user_of(svc, "Chief Digital Officer").user_id
    r = client.get(f"/distributors/{did}", params={"user_id": cdo})
    assert r.status_code == 403 and "aggregates only" in r.json()["detail"]


def test_every_distributor_page_query_goes_through_the_guard(svc):
    did, terr = disputing("IN")[0]
    v = svc.distributor_view(user_of(svc, "Territory Manager", territory=terr).user_id, did)
    for sec in v.sections.values():
        for item in sec.sql:
            assert item.sql.lstrip().upper().startswith("WITH") and "LIMIT 1000" in item.sql
