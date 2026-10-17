import duckdb

from app.config import ROW_LIMIT, WAREHOUSE_PATH


def connect() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect(str(WAREHOUSE_PATH), read_only=True)
    con.execute("SET enable_external_access=false")
    return con


def run(con: duckdb.DuckDBPyConnection, sql: str, params: list | None = None, limit: int = ROW_LIMIT):
    cur = con.execute(sql, params or [])
    cols = [d[0] for d in cur.description]
    rows = cur.fetchmany(limit)
    return cols, rows
