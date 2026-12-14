import datetime as dt
from decimal import Decimal

from analytics_agent_evals.results import ResultSet, compare, normalize_value


def rs(*rows, cols=("a", "b")):
    return ResultSet(list(cols), list(rows))


def test_normalize_value():
    assert normalize_value(Decimal("1.50")) == 1.5
    assert normalize_value(3) == 3.0
    assert normalize_value(dt.date(2026, 10, 1)) == "2026-10-01"
    assert normalize_value(float("nan")) is None


def test_unordered_ignores_row_order_and_names():
    exp = rs(("x", 1.0), ("y", 2.0))
    act = ResultSet(["cat", "val"], [("y", 2.0), ("x", 1.0)])
    assert compare(exp, act).match


def test_ordered_respects_row_order():
    exp = rs(("x", 1.0), ("y", 2.0))
    assert not compare(exp, rs(("y", 2.0), ("x", 1.0)), ordered=True).match


def test_float_tolerance():
    assert compare(rs(("x", 0.1234567)), rs(("x", 0.12345671))).match
    assert not compare(rs(("x", 0.1234)), rs(("x", 0.1235))).match


def test_shape_mismatch_reasons():
    assert "column count" in compare(rs(("x", 1.0)), ResultSet(["a"], [("x",)])).reason
    assert "row count" in compare(rs(("x", 1.0)), rs(("x", 1.0), ("y", 2.0))).reason


def test_null_equals_null():
    assert compare(rs(("x", None)), rs(("x", None))).match
