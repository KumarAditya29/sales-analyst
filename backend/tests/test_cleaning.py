import pytest

from app import db
from app.semantic.catalog import SCOPE_DOMAINS, load_catalog

cat = load_catalog()


@pytest.fixture(scope="module")
def con():
    return db.connect()


def q(con, names, select):
    return con.execute(cat.with_clause(names) + "\n" + select).fetchall()


def test_catalog_references_only_real_tables(con):
    real = {r[0] for r in con.execute("select table_name from information_schema.tables").fetchall()}
    for c in cat.ctes.values():
        assert set(c.tables) <= real, c.name


def test_boundary_ctes_expose_scope_columns(con):
    for c in cat.ctes.values():
        if c.scoped:
            cur = con.execute(cat.with_clause([c.name]) + f"\nselect * from {c.name} limit 0")
            cols = {d[0] for d in cur.description}
            assert {"region", "sub_region", "terr", "distributor_id"} <= cols, c.name
    assert {c.scoped for c in cat.ctes.values() if c.scoped} == SCOPE_DOMAINS


def test_exact_sell_in_duplicates_removed(con):
    raw = con.execute("select count(*) from sell_in_orders").fetchone()[0]
    assert q(con, ["si"], "select count(*) from si")[0][0] == raw - 252


def test_exact_return_duplicates_removed(con):
    raw = con.execute("select count(*) from returns").fetchone()[0]
    assert q(con, ["rt"], "select count(*) from rt")[0][0] == raw - 19


def test_every_line_resolves_to_a_current_territory(con):
    n = q(con, ["si_c"], "select count(*) from si_c where terr not in (select territory_code from territories)")[0][0]
    assert n == 0
    # joins do not drop or multiply lines
    assert q(con, ["si_c"], "select count(*) from si_c")[0][0] == q(con, ["si"], "select count(*) from si")[0][0]


def test_legacy_codes_do_not_split_a_territory(con):
    # exact territory_code would give 24.42M for BR-S01 in FY2026; home territory gives 27.06M (findings H8)
    rows = q(con, ["si_usd"], """select round(sum(usd_ord) / 1e6, 2) from si_usd
        where terr = 'BR-S01' and order_date between date '2025-10-01' and date '2026-09-30'""")
    assert rows[0][0] == pytest.approx(27.06, abs=0.01)


def test_no_null_usd_amounts(con):
    assert q(con, ["si_usd"], "select count(*) from si_usd where usd_ord is null or usd_inv is null")[0][0] == 0
    assert q(con, ["rt_usd"], "select count(*) from rt_usd where usd is null")[0][0] == 0
    assert q(con, ["sc_usd"], "select count(*) from sc_usd where usd is null")[0][0] == 0
    assert q(con, ["ar"], "select count(*) from ar where to_usd is null")[0][0] == 0


def test_fy2026_usd_sales_matches_findings(con):
    def total(cond):
        return q(con, ["si_usd"], f"""select sum(usd_ord) / 1e6 from si_usd where {cond}
            and order_date between date '2025-10-01' and date '2026-09-30'""")[0][0]

    assert total("quantity > 0") == pytest.approx(560.3, abs=0.05)  # findings H7: Sales, positive lines
    assert total("true") == pytest.approx(559.9, abs=0.05)  # findings H8: all lines
    # the mixed-currency sum the old bot used was 9,110.5M


def test_scope_predicate_filters_the_boundary(con):
    sql = cat.with_clause(["si_usd"], {"sell_in": "terr = 'BR-S01'"}) + "\nselect distinct terr from si_usd"
    assert con.execute(sql).fetchall() == [("BR-S01",)]
