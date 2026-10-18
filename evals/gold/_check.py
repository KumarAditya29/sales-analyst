"""Run one gold file (prelude + body) against the warehouse, read-only. Usage: python evals/gold/_check.py q02 [user-sql-file]"""
import sys
from pathlib import Path
import duckdb

HERE = Path(__file__).parent
WH = HERE.parents[1] / "pack" / "data" / "warehouse.duckdb"


def run_gold(name: str):
    body = (HERE / f"{name}.sql").read_text()
    sql = "with " + (HERE / "_prelude.sql").read_text() + "\n" + body
    con = duckdb.connect(str(WH), read_only=True)
    cur = con.execute(sql)
    cols = [c[0] for c in cur.description]
    return cols, cur.fetchall()


if __name__ == "__main__":
    for n in sys.argv[1:]:
        cols, rows = run_gold(n)
        print(n, cols)
        for r in rows[:20]:
            print("  ", r)
