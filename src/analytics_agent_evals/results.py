"""Normalize SQL results and compare them by value, not by SQL text.

Phase 1 rules (deliberately strict; relaxed rules such as column re-alignment
arrive with the scorer in Phase 3 and will be documented in an ADR):

- Column *names* are ignored; column *count and order* must match.
- Row order matters only when ``ordered`` is true; otherwise rows are sorted
  canonically before comparison.
- Numbers compare with a relative tolerance; ints and floats are interchangeable.
- NULL equals NULL. Dates and timestamps compare by ISO string.
"""

from __future__ import annotations

import datetime as dt
import math
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

import duckdb

Value = str | float | bool | None


@dataclass(frozen=True)
class ResultSet:
    columns: list[str]
    rows: list[tuple[Value, ...]]

    def to_json(self) -> dict[str, Any]:
        return {"columns": self.columns, "rows": [list(r) for r in self.rows]}

    def canonical(self) -> ResultSet:
        """Same rows in a deterministic order (for unordered results)."""
        return ResultSet(self.columns, sorted(self.rows, key=_sort_key))

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> ResultSet:
        return cls(list(data["columns"]), [tuple(r) for r in data["rows"]])


@dataclass(frozen=True)
class Comparison:
    match: bool
    reason: str = ""


def normalize_value(v: Any) -> Value:
    if v is None or isinstance(v, (str, bool)):
        return v
    if isinstance(v, (int, float, Decimal)):
        f = float(v)
        return None if math.isnan(f) else f
    if isinstance(v, (dt.date, dt.datetime)):
        return v.isoformat()
    return str(v)


def run_query(con: duckdb.DuckDBPyConnection, sql: str) -> ResultSet:
    cur = con.execute(sql)
    columns = [d[0] for d in cur.description]
    rows = [tuple(normalize_value(v) for v in row) for row in cur.fetchall()]
    return ResultSet(columns, rows)


def _sort_key(row: tuple[Value, ...]) -> tuple:
    # Round floats so near-equal values sort the same way on both sides.
    return tuple(
        (0, "") if v is None else (1, f"{v:.6g}") if isinstance(v, float) else (2, str(v))
        for v in row
    )


def _values_equal(a: Value, b: Value, rel_tol: float) -> bool:
    if isinstance(a, float) and isinstance(b, float):
        return math.isclose(a, b, rel_tol=rel_tol, abs_tol=1e-9)
    return a == b


def compare(
    expected: ResultSet, actual: ResultSet, *, ordered: bool = False, rel_tol: float = 1e-6
) -> Comparison:
    if len(expected.columns) != len(actual.columns):
        return Comparison(
            False, f"column count {len(actual.columns)} != expected {len(expected.columns)}"
        )
    if len(expected.rows) != len(actual.rows):
        return Comparison(False, f"row count {len(actual.rows)} != expected {len(expected.rows)}")
    exp_rows, act_rows = expected.rows, actual.rows
    if not ordered:
        exp_rows, act_rows = sorted(exp_rows, key=_sort_key), sorted(act_rows, key=_sort_key)
    for i, (er, ar) in enumerate(zip(exp_rows, act_rows)):
        for j, (ev, av) in enumerate(zip(er, ar)):
            if not _values_equal(ev, av, rel_tol):
                return Comparison(
                    False, f"row {i} col {expected.columns[j]}: got {av!r}, expected {ev!r}"
                )
    return Comparison(True)
