import threading

import duckdb

from app.config import ROW_LIMIT, WAREHOUSE_PATH

QUERY_TIMEOUT_S = 20.0


class QueryTimeout(Exception):
    pass


def connect() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect(str(WAREHOUSE_PATH), read_only=True)
    con.execute("SET enable_external_access=false")
    con.execute("SET threads=1")  # parallel float sums differ in the last digits between runs; keep answers reproducible
    return con


def run(con: duckdb.DuckDBPyConnection, sql: str, limit: int = ROW_LIMIT, timeout: float = QUERY_TIMEOUT_S):
    timer = threading.Timer(timeout, con.interrupt)
    timer.start()
    try:
        cur = con.execute(sql)
        cols = [d[0] for d in cur.description]
        return cols, cur.fetchmany(limit)
    except duckdb.InterruptException:
        raise QueryTimeout(f"The query ran longer than {timeout:g}s and was stopped.") from None
    finally:
        timer.cancel()
