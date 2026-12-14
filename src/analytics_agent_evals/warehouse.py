"""Open the synthetic warehouse as a locked-down DuckDB connection.

Parquet files are loaded into an in-memory database, then external access
(file reads, HTTP, extensions) is switched off and the configuration is locked.
Any SQL run on the returned connection can therefore only see the nine tables.
SQL-level guardrails (SELECT-only, allow-listed tables, row limits) come on top
of this in the agent layer; the connection itself is the last line of defence.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import duckdb

from analytics_agent_evals.datagen import TABLES

DEFAULT_DATA_DIR = Path("data/warehouse")


def connect(data_dir: Path = DEFAULT_DATA_DIR) -> duckdb.DuckDBPyConnection:
    data_dir = Path(data_dir)
    missing = [t for t in TABLES if not (data_dir / f"{t}.parquet").exists()]
    if missing:
        raise FileNotFoundError(
            f"missing parquet files in {data_dir}: {missing}. Run `uv run aae-generate` first."
        )
    con = duckdb.connect(":memory:")
    for table in TABLES:
        path = (data_dir / f"{table}.parquet").resolve().as_posix()
        con.execute(f"CREATE TABLE {table} AS SELECT * FROM read_parquet('{path}')")
    con.execute("SET enable_external_access = false")
    con.execute("SET lock_configuration = true")
    return con


def table_fingerprint(con: duckdb.DuckDBPyConnection, table: str) -> str:
    """Order-independent content hash of a table (row count + md5 of sorted rows)."""
    cols = [r[0] for r in con.execute(f"DESCRIBE {table}").fetchall()]
    row_expr = " || '|' || ".join(f"coalesce(CAST({c} AS VARCHAR), '∅')" for c in cols)
    rows = con.execute(f"SELECT {row_expr} AS r FROM {table} ORDER BY r").fetchall()
    h = hashlib.sha256()
    for (r,) in rows:
        h.update(r.encode())
        h.update(b"\n")
    return f"{len(rows)}:{h.hexdigest()[:16]}"


def data_fingerprint(con: duckdb.DuckDBPyConnection) -> dict[str, str]:
    return {t: table_fingerprint(con, t) for t in TABLES}
