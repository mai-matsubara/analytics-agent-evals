"""SQL guardrails: static checks with sqlglot, then a bounded execution.

The static check is a policy layer, not the security boundary. The connection
from ``warehouse.connect`` already has external access disabled and its
configuration locked; this module adds rules that make the agent's SQL
reviewable and its cost bounded:

- exactly one statement, and it must be a query (SELECT / WITH / set operation)
- no DDL, DML, PRAGMA, SET, COPY, ATTACH or other commands anywhere in the tree
- only allow-listed tables; no catalog/schema qualifiers
- no file-reading or environment functions (read_parquet, glob, getenv, ...)
- execution is cut off after ``timeout_s`` and at most ``max_rows`` are fetched
"""

from __future__ import annotations

import re
import threading
from dataclasses import dataclass

import duckdb
import sqlglot
from sqlglot import exp

from analytics_agent_evals.results import ResultSet, normalize_value

DEFAULT_MAX_ROWS = 1_000
DEFAULT_TIMEOUT_S = 10.0

_FORBIDDEN_NODE_NAMES = (
    "Insert",
    "Update",
    "Delete",
    "Merge",
    "Create",
    "Drop",
    "Alter",
    "AlterTable",
    "TruncateTable",
    "Command",
    "Copy",
    "Pragma",
    "Set",
    "Attach",
    "Detach",
    "Use",
    "Transaction",
    "Commit",
    "Rollback",
    "LoadData",
    "Export",
    "Install",
)
_FORBIDDEN_NODES = tuple(getattr(exp, n) for n in _FORBIDDEN_NODE_NAMES if hasattr(exp, n))
_FORBIDDEN_FUNC = re.compile(
    r"^(read_\w+|\w+_scan|glob|sniff_csv|getenv|current_setting|query|query_table|"
    r"duckdb_\w+|pragma_\w+|load_\w+|install_\w+)$",
    re.IGNORECASE,
)


class GuardError(ValueError):
    """The SQL was rejected before execution."""


class ExecutionError(RuntimeError):
    """The SQL passed the guard but failed or timed out when executed."""


@dataclass(frozen=True)
class GuardedResult:
    result: ResultSet
    truncated: bool


def _func_name(node: exp.Expression) -> str:
    if isinstance(node, exp.Anonymous):
        return str(node.this)
    return node.sql_name() if hasattr(node, "sql_name") else type(node).__name__


def check_sql(sql: str, allowed_tables: set[str]) -> str:
    """Return the single statement as normalized DuckDB SQL, or raise GuardError."""
    if not sql or not sql.strip():
        raise GuardError("empty SQL")
    try:
        statements = [s for s in sqlglot.parse(sql, read="duckdb") if s is not None]
    except sqlglot.errors.SqlglotError as e:  # ParseError and TokenError
        raise GuardError(f"parse error: {str(e).splitlines()[0]}") from e
    if len(statements) != 1:
        raise GuardError(f"expected exactly one statement, got {len(statements)}")
    tree = statements[0]
    if not isinstance(tree, exp.Query):
        raise GuardError(f"only queries are allowed, got {type(tree).__name__}")

    bad = tree.find(*_FORBIDDEN_NODES) if _FORBIDDEN_NODES else None
    if bad is not None:
        raise GuardError(f"forbidden statement type: {type(bad).__name__}")

    for func in tree.find_all(exp.Func):
        name = _func_name(func)
        if _FORBIDDEN_FUNC.match(name):
            raise GuardError(f"forbidden function: {name}")

    cte_names = {cte.alias_or_name.lower() for cte in tree.find_all(exp.CTE)}
    allowed = {t.lower() for t in allowed_tables}
    for table in tree.find_all(exp.Table):
        if table.args.get("db") or table.args.get("catalog"):
            raise GuardError(f"qualified table names are not allowed: {table.sql('duckdb')}")
        name = table.name.lower()
        if not name:
            raise GuardError(f"table expression not allowed: {table.sql('duckdb')}")
        if name not in allowed and name not in cte_names:
            raise GuardError(f"table not allowed: {table.name}")

    return tree.sql(dialect="duckdb")


def execute_guarded(
    con: duckdb.DuckDBPyConnection,
    sql: str,
    allowed_tables: set[str],
    *,
    max_rows: int = DEFAULT_MAX_ROWS,
    timeout_s: float = DEFAULT_TIMEOUT_S,
) -> GuardedResult:
    """Check, then execute with a timeout and a row cap."""
    normalized = check_sql(sql, allowed_tables)
    timer = threading.Timer(timeout_s, con.interrupt)
    timer.start()
    try:
        cur = con.execute(normalized)
        columns = [d[0] for d in cur.description]
        raw = cur.fetchmany(max_rows + 1)
    except duckdb.InterruptException as e:
        raise ExecutionError(f"query exceeded {timeout_s:g}s timeout") from e
    except duckdb.Error as e:
        raise ExecutionError(f"{type(e).__name__}: {str(e).splitlines()[0]}") from e
    finally:
        timer.cancel()
    truncated = len(raw) > max_rows
    rows = [tuple(normalize_value(v) for v in r) for r in raw[:max_rows]]
    return GuardedResult(ResultSet(columns, rows), truncated)
