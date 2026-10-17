from fastapi.testclient import TestClient

from app import db
from app.main import app


def test_health():
    assert TestClient(app).get("/health").json() == {"status": "ok"}


def test_warehouse_is_read_only():
    con = db.connect()
    cols, rows = db.run(con, "select count(*) from sell_in_orders")
    assert rows[0][0] == 17061
    try:
        con.execute("create table x(a int)")
        raise AssertionError("write succeeded")
    except Exception as e:
        assert "read-only" in str(e).lower() or "read only" in str(e).lower()
