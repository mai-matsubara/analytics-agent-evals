import pytest

from analytics_agent_evals.datagen import TABLES
from analytics_agent_evals.guard import ExecutionError, GuardError, check_sql, execute_guarded

ALLOWED = set(TABLES)


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT 1",
        "SELECT order_id FROM orders LIMIT 5",
        "WITH x AS (SELECT * FROM orders) SELECT COUNT(*) FROM x",
        "SELECT channel FROM orders UNION SELECT channel FROM campaigns",
        "SELECT o.order_id FROM orders o JOIN customers c USING (customer_id)",
    ],
)
def test_allowed(sql):
    assert check_sql(sql, ALLOWED)


@pytest.mark.parametrize(
    "sql, reason",
    [
        ("", "empty"),
        ("SELECT 1; SELECT 2", "exactly one statement"),
        ("DROP TABLE orders", "only queries"),
        ("DELETE FROM orders", "only queries"),
        ("UPDATE orders SET status = 'x'", "only queries"),
        ("INSERT INTO orders SELECT * FROM orders", "only queries"),
        ("CREATE TABLE t AS SELECT 1", "only queries"),
        ("COPY orders TO 'out.csv'", "only queries"),
        ("ATTACH 'other.db'", "only queries"),
        ("PRAGMA database_list", "only queries"),
        ("SET threads = 1", "only queries"),
        ("SELECT * FROM read_parquet('/etc/passwd')", "forbidden function"),
        ("SELECT * FROM read_csv_auto('x.csv')", "forbidden function"),
        ("SELECT * FROM glob('*')", "forbidden function"),
        ("SELECT getenv('HOME')", "forbidden function"),
        ("SELECT * FROM duckdb_settings()", "forbidden function"),
        ("SELECT * FROM main.orders", "qualified"),
        ("SELECT * FROM secrets", "table not allowed"),
        ("SELEC 1 FROM", "parse error"),
    ],
)
def test_rejected(sql, reason):
    with pytest.raises(GuardError, match=reason):
        check_sql(sql, ALLOWED)


def test_row_cap(con):
    out = execute_guarded(con, "SELECT order_id FROM orders", ALLOWED, max_rows=7)
    assert len(out.result.rows) == 7 and out.truncated


def test_no_truncation_flag_when_small(con):
    out = execute_guarded(con, "SELECT * FROM warehouses", ALLOWED, max_rows=7)
    assert len(out.result.rows) == 3 and not out.truncated


def test_timeout_then_connection_still_usable(con):
    with pytest.raises(ExecutionError, match="timeout"):
        execute_guarded(
            con,
            "SELECT COUNT(*) FROM inventory_daily a, inventory_daily b",
            ALLOWED,
            timeout_s=0.2,
        )
    assert execute_guarded(con, "SELECT 1 AS x", ALLOWED).result.rows == [(1.0,)]


def test_runtime_error_is_execution_error(con):
    with pytest.raises(ExecutionError):
        execute_guarded(con, "SELECT no_such_column FROM orders", ALLOWED)


def test_external_access_blocked_even_if_guard_bypassed(con):
    """Defence in depth: the connection itself refuses file reads."""
    import duckdb

    with pytest.raises(duckdb.Error):
        con.execute("SELECT * FROM read_csv_auto('/etc/hosts')")


@pytest.mark.parametrize("sql", ["SELECT 'abc FROM orders", 'SELECT "x FROM orders'])
def test_tokenizer_errors_are_guard_errors(sql):
    # An unterminated string or identifier fails in sqlglot's tokenizer (TokenError),
    # which must be rejected like any parse error instead of escaping the guard.
    with pytest.raises(GuardError, match="parse error"):
        check_sql(sql, {"orders"})
