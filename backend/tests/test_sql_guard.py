import pytest

from app import db
from app.guard.sql_guard import GuardError, validate
from app.semantic.catalog import load_catalog
from app.semantic.compiler import MetricQuery, compile_query

cat = load_catalog()
ALLOWED = {t for c in cat.ctes.values() for t in c.tables}
BASE = set(cat.ctes) | {f"{c.name}_all" for c in cat.ctes.values() if c.scoped}
SCOPE = {d: "true" for d in ("sell_in", "returns", "targets", "dealer_scans", "receivables", "schemes_credits")}


def code(sql, **kw):
    with pytest.raises(GuardError) as e:
        validate(sql, ALLOWED, **kw)
    return e.value.code


@pytest.mark.parametrize("sql", [
    "drop table sell_in_orders",
    "insert into returns select * from returns",
    "update returns set quantity = 0",
    "delete from returns",
    "create table x as select 1",
    "attach 'x.db' as y",
    "copy returns to '/tmp/x.csv'",
    "pragma database_list",
    "install httpfs",
    "load httpfs",
    "set enable_external_access = true",
    "describe returns",
    "call pragma_version()",
])
def test_non_select_statements_are_rejected(sql):
    assert code(sql) == "not_select"


def test_multiple_statements_rejected_even_with_comments():
    assert code("select 1 from returns; drop table returns") == "multiple_statements"
    assert code("select 1 from returns; -- harmless\n select 2 from returns") == "multiple_statements"


@pytest.mark.parametrize("sql", [
    "select * from read_csv('/etc/passwd')",
    "select * from read_parquet('x.parquet')",
    "select * from glob('/*')",
    "select * from duckdb_tables()",
    "select getenv('HOME')",
    "select * from returns where return_id = (select read_text('/etc/passwd'))",
])
def test_file_and_engine_functions_rejected(sql):
    assert code(sql) in {"denied_function", "table_not_allowed"}


@pytest.mark.parametrize("sql", [
    "select * from users_and_roles",
    "select * from old_bot_usage_log",
    "select * from table_load_log",
    "select * from permission_matrix",
    "select * from returns r join users_and_roles u on 1=1",
    "select * from (select * from users_and_roles) x",
    "with a as (select * from users_and_roles) select * from a",
    "select * from 'x.csv'",
])
def test_tables_off_the_allowlist_rejected(sql):
    assert code(sql) == "table_not_allowed"


@pytest.mark.parametrize("sql", [
    "select * from main.returns",
    "select * from information_schema.tables",
    "select * from warehouse.main.returns",
    "select * from duckdb_catalog.main.returns",
])
def test_qualified_tables_rejected(sql):
    assert code(sql) == "qualified_table"


def test_comment_tricks_do_not_hide_anything():
    assert code("select * from returns /* ; drop table returns */ ; drop table x") == "multiple_statements"
    assert code("select 1 /* from returns */ from users_and_roles") == "table_not_allowed"


def test_limit_is_appended_and_capped():
    assert "LIMIT 1000" in validate("select * from returns", ALLOWED, row_limit=1000)
    assert "LIMIT 5" in validate("select * from returns limit 5", ALLOWED, row_limit=1000)
    assert code("select * from returns limit 5000", row_limit=1000) == "bad_limit"
    assert code("select * from returns limit (select 1)", row_limit=1000) == "bad_limit"


def test_union_and_cte_names_are_allowed():
    out = validate("with a as (select * from returns) select * from a union all select * from a", ALLOWED)
    assert "UNION ALL" in out


def test_raw_tables_only_inside_the_cleaning_layer():
    # reading a raw table in the final select would bypass the scope predicate
    assert code("with si as (select distinct * from sell_in_orders) select * from sell_in_orders", base_ctes=BASE) == "raw_table_outside_scope_layer"
    assert code("with fact as (select * from sell_in_orders) select * from fact", base_ctes=BASE) == "raw_table_outside_scope_layer"
    validate("with si as (select distinct * from sell_in_orders) select * from si", ALLOWED, base_ctes=BASE)


@pytest.mark.parametrize("metric,dims", [("sales_gross", ["territory"]), ("net_sales", ["component"]), ("target_achievement", ["quarter"]),
                                         ("sales_packs", ["month"]), ("returns", ["reason"]),
                                         ("achievement_net_of_later_returns", ["territory"]), ("sell_through_ratio", ["territory"]),
                                         ("overdue", ["territory"]), ("receivables_outstanding", ["region"]), ("disputed", ["region"]), ("credits_pending", ["credit"]), ("return_rate_period", ["month"]), ("credit_issue_days", ["scheme_type"]), ("return_rate_season", ["season"])])
def test_every_compiled_metric_passes_the_guard_and_returns_the_same_rows(metric, dims):
    from datetime import date
    q = MetricQuery(metric_id=metric, start=date(2025, 7, 1), end=date(2025, 9, 30), group_by=dims)
    sql = compile_query(q, cat, SCOPE).sql
    guarded = validate(sql, ALLOWED, base_ctes=BASE)
    con = db.connect()
    assert con.execute(guarded).fetchall() == con.execute(sql).fetchall()


def test_a_metric_that_reads_a_raw_table_in_its_fact_sql_is_caught():
    from datetime import date
    bad = cat.model_copy(deep=True)
    bad.metrics["sales_gross"].fact_sql = "select order_date d, 'x' region, 'x' sub_region, 'x' terr, 'x' distributor_id, 'USD' currency, 1 local_amt, 1 usd_amt from sell_in_orders"
    sql = compile_query(MetricQuery(metric_id="sales_gross", start=date(2025, 7, 1), end=date(2025, 9, 30)), bad, SCOPE).sql
    assert code(sql, base_ctes=BASE) == "raw_table_outside_scope_layer"
