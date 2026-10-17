"""Read-only SQL validation. Everything that runs against the warehouse passes through `validate`.
Defence in depth: the compiler only emits SELECTs over the allowlist, and this guard checks that again on the
final text, so a bug in a metric definition or the compiler cannot open the warehouse up."""
import sqlglot
import sqlglot.expressions as exp
from sqlglot.errors import SqlglotError

from app.config import ROW_LIMIT

ALLOWED_ROOTS = (exp.Select, exp.Union)
# Functions that read files, the environment or engine internals.
DENIED_FUNCTIONS = {
    "read_csv", "read_csv_auto", "read_parquet", "read_json", "read_json_auto", "read_ndjson", "read_text",
    "read_blob", "parquet_scan", "csv_scan", "glob", "getenv", "current_setting", "query", "query_table",
    "sniff_csv", "load_extension", "install_extension", "which_secret", "duckdb_secrets",
}
DENIED_PREFIXES = ("duckdb_", "pragma_", "read_", "iceberg_", "delta_", "sqlite_")


class GuardError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def _enclosing_cte(node: exp.Expression) -> str | None:
    cte = node.find_ancestor(exp.CTE)
    return cte.alias_or_name if cte else None


def validate(
    sql: str,
    allowed_tables: set[str],
    base_ctes: set[str] | None = None,
    row_limit: int = ROW_LIMIT,
) -> str:
    """Return the SQL to run (re-rendered from the parse tree, comments dropped, LIMIT enforced) or raise GuardError.

    allowed_tables: warehouse tables a query may read at all.
    base_ctes: if given, warehouse tables may only be read inside these named CTEs (the cleaning and scope layer);
        anywhere else, including metric fact SQL and the final select, only CTE names are allowed.
    """
    try:
        statements = sqlglot.parse(sql, dialect="duckdb")
    except SqlglotError as e:
        raise GuardError("parse_error", f"Could not parse the SQL: {type(e).__name__}") from None
    statements = [s for s in statements if s is not None]
    if len(statements) != 1:
        raise GuardError("multiple_statements", "Exactly one statement is allowed.")
    tree = statements[0]
    if not isinstance(tree, ALLOWED_ROOTS):
        raise GuardError("not_select", f"Only SELECT is allowed, got {type(tree).__name__}.")

    cte_names = {c.alias_or_name for c in tree.find_all(exp.CTE)}
    for node in tree.walk():
        if isinstance(node, (exp.Command, exp.Pragma, exp.Attach, exp.Copy, exp.Install, exp.Set, exp.Insert,
                             exp.Update, exp.Delete, exp.Create, exp.Drop, exp.Alter, exp.Use, exp.Describe)):
            raise GuardError("not_select", f"{type(node).__name__} is not allowed.")
        if isinstance(node, exp.Anonymous) or isinstance(node, exp.Func) and not isinstance(node, exp.Table):
            name = (node.name or node.sql_name() or "").lower()
            if name in DENIED_FUNCTIONS or name.startswith(DENIED_PREFIXES):
                raise GuardError("denied_function", f"Function {name} is not allowed.")
        if isinstance(node, exp.Table):
            if not isinstance(node.this, exp.Identifier):
                raise GuardError("denied_function", "Table functions are not allowed.")
            if node.args.get("db") or node.args.get("catalog"):
                raise GuardError("qualified_table", "Qualified table names are not allowed.")
            name = node.name
            if name in cte_names:
                continue
            if name not in allowed_tables:
                raise GuardError("table_not_allowed", f"Table {name} is not on the allowlist.")
            if base_ctes is not None and _enclosing_cte(node) not in base_ctes:
                raise GuardError("raw_table_outside_scope_layer",
                                 f"Table {name} may only be read inside the cleaning layer, where access scope is applied.")

    limit = tree.args.get("limit")
    if limit is None:
        tree = tree.limit(row_limit)
    else:
        n = limit.expression
        if not (isinstance(n, exp.Literal) and n.is_int and int(n.this) <= row_limit):
            raise GuardError("bad_limit", f"LIMIT must be a number no larger than {row_limit}.")
    return tree.sql(dialect="duckdb", pretty=True)
