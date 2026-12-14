"""Normalize SQL results and compare them by value, not by SQL text.

Rules (ADR-0007):

- Column *names* are ignored. Columns are matched by value: the actual result
  may order its columns differently and may carry up to ``MAX_EXTRA_COLUMNS``
  extra columns, as long as some choice of its columns reproduces the expected
  result exactly. Row count must match.
- Row order matters only when ``ordered`` is true; otherwise rows are sorted
  canonically before comparison.
- Numbers compare with a relative tolerance; ints and floats are interchangeable.
  Ratios are not rescaled: 0.25 and 25 (percent) are different answers.
- NULL equals NULL. Dates compare by ISO string; a timestamp at midnight is
  treated as its date, and a month label ``YYYY-MM`` equals ``YYYY-MM-01``.
"""

from __future__ import annotations

import datetime as dt
import itertools
import math
import re
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

import duckdb

Value = str | float | bool | None

MAX_EXTRA_COLUMNS = 3
MAX_PROJECTIONS = 5_000
_MONTH = re.compile(r"^\d{4}-\d{2}$")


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
    projection: tuple[int, ...] | None = None  # actual column indexes used, if not 1:1


def normalize_value(v: Any) -> Value:
    if v is None or isinstance(v, (str, bool)):
        return v
    if isinstance(v, (int, float, Decimal)):
        f = float(v)
        return None if math.isnan(f) else f
    if isinstance(v, dt.datetime):
        if v.time() == dt.time(0) and v.tzinfo is None:
            return v.date().isoformat()
        return v.isoformat()
    if isinstance(v, dt.date):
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
    if isinstance(a, str) and isinstance(b, str) and a != b:
        if _MONTH.match(a):
            return b == f"{a}-01"
        if _MONTH.match(b):
            return a == f"{b}-01"
    return a == b


def _canonical_month(v: Value) -> Value:
    return f"{v}-01" if isinstance(v, str) and _MONTH.match(v) else v


def compare(
    expected: ResultSet,
    actual: ResultSet,
    *,
    ordered: bool = False,
    rel_tol: float = 1e-6,
    align_columns: bool = True,
) -> Comparison:
    """Strict positional comparison first; then, if allowed, value-based column alignment."""
    strict = _compare_positional(expected, actual, ordered=ordered, rel_tol=rel_tol)
    if strict.match or not align_columns:
        return strict
    n_exp, n_act = len(expected.columns), len(actual.columns)
    if n_act < n_exp or n_act - n_exp > MAX_EXTRA_COLUMNS:
        return strict
    if len(expected.rows) != len(actual.rows):
        return strict
    for i, cols in enumerate(itertools.permutations(range(n_act), n_exp)):
        if i >= MAX_PROJECTIONS:
            break
        if cols == tuple(range(n_exp)) and n_act == n_exp:
            continue  # already tried as the strict comparison
        projected = ResultSet(
            [actual.columns[c] for c in cols], [tuple(r[c] for c in cols) for r in actual.rows]
        )
        if _compare_positional(expected, projected, ordered=ordered, rel_tol=rel_tol).match:
            return Comparison(True, "matched after column alignment", projection=cols)
    return strict


def _compare_positional(
    expected: ResultSet, actual: ResultSet, *, ordered: bool, rel_tol: float
) -> Comparison:
    if len(expected.columns) != len(actual.columns):
        return Comparison(
            False, f"column count {len(actual.columns)} != expected {len(expected.columns)}"
        )
    if len(expected.rows) != len(actual.rows):
        return Comparison(False, f"row count {len(actual.rows)} != expected {len(expected.rows)}")
    exp_rows = [tuple(_canonical_month(v) for v in r) for r in expected.rows]
    act_rows = [tuple(_canonical_month(v) for v in r) for r in actual.rows]
    if not ordered:
        exp_rows, act_rows = sorted(exp_rows, key=_sort_key), sorted(act_rows, key=_sort_key)
    for i, (er, ar) in enumerate(zip(exp_rows, act_rows)):
        for j, (ev, av) in enumerate(zip(er, ar)):
            if not _values_equal(ev, av, rel_tol):
                return Comparison(
                    False, f"row {i} col {expected.columns[j]}: got {av!r}, expected {ev!r}"
                )
    return Comparison(True)
