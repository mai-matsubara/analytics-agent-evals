import pytest

from analytics_agent_evals.cases import load_cases
from analytics_agent_evals.results import ResultSet, compare, run_query
from analytics_agent_evals.scoring import score_result, sql_hints

CASES = {c.id: c for c in load_cases()}
EXP = ResultSet(["channel", "rate"], [("app", 0.1), ("web", 0.2)])


def test_columns_aligned_by_value():
    act = ResultSet(["rate", "n", "channel"], [(0.2, 5.0, "web"), (0.1, 3.0, "app")])
    cmp = compare(EXP, act)
    assert cmp.match and cmp.projection == (2, 0)
    assert not compare(EXP, act, align_columns=False).match


def test_too_many_extra_columns_or_missing_column_fail():
    wide = ResultSet(list("abcdef"), [("app", 0.1, 1, 2, 3, 4), ("web", 0.2, 1, 2, 3, 4)])
    assert not compare(EXP, wide).match
    narrow = ResultSet(["rate"], [(0.1,), (0.2,)])
    assert "column count" in compare(EXP, narrow).reason


def test_percent_is_not_rescaled():
    act = ResultSet(["channel", "rate"], [("app", 10.0), ("web", 20.0)])
    assert not compare(EXP, act).match


@pytest.mark.parametrize("label", ["2026-10", "2026-10-01"])
def test_month_labels(label):
    exp = ResultSet(["m", "v"], [("2026-10-01", 1.0)])
    assert compare(exp, ResultSet(["m", "v"], [(label, 1.0)])).match


def test_midnight_timestamp_reads_as_date(con):
    r = run_query(con, "SELECT date_trunc('month', TIMESTAMP '2026-10-15 10:00') AS m")
    assert r.rows == [("2026-10-01",)]


def row(decision, **kw):
    return {"decision": decision, "columns": [], "rows": [], "attempts": 1, **kw}


@pytest.mark.parametrize(
    ("case_id", "result", "category"),
    [
        ("q001", row("clarify"), "unnecessary_decline"),
        ("q010", row("answer"), "missed_decline"),
        ("q010", row("decline_out_of_range"), "wrong_decline_type"),
        ("q001", row("error", attempt_errors=["guard"], error="no valid SQL"), "no_valid_sql"),
        ("q001", row("error", attempts=0, error="401"), "model_error"),
        ("q001", row("answer", columns=["x"], rows=[[1.0], [2.0]]), "shape_mismatch"),
        ("q001", row("answer", columns=["x"], rows=[[1.0]]), "wrong_values"),
    ],
)
def test_failure_categories(con, case_id, result, category):
    case = CASES[case_id]
    expected = run_query(con, case.gold_sql_text()) if case.gold_sql else None
    s = score_result(case, result, expected)
    assert not s.correct and s.category == category


def test_hints_name_missing_filters():
    case = CASES["q001"]
    hints = sql_hints(
        case, "SELECT SUM(x) FROM orders WHERE order_date >= current_date", case.gold_sql_text()
    )
    assert {"missing_test_customer_filter", "missing_cancelled_filter"} <= set(hints)
    assert {"time_window_not_literal_or_different", "used_wall_clock_date"} <= set(hints)
    assert sql_hints(case, case.gold_sql_text(), case.gold_sql_text()) == []


def test_storefront_vs_marketing_channel_hint():
    case = CASES["q006"]
    sql = case.gold_sql_text() + " -- JOIN campaigns"
    assert "used_marketing_channel_instead_of_storefront" in sql_hints(
        case, sql, case.gold_sql_text()
    )
